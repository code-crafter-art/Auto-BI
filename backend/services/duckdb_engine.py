"""
DuckDB 分析引擎（支持 Olist 9 表企业数仓 + 用户上传文件会话级临时库）

特性：
- 零运维进程内 OLAP 引擎，窗口函数/日期函数比 SQLite 更接近现代数仓
- 上传 CSV / Excel / Parquet / JSON / SQLite 后可立即注册为 SQL 表直接查询
- 查询超时中断 (conn.interrupt()) + 安全 JSON 序列化
- 若 DuckDB 仓库尚未导入，平滑回退到现有 SQLite 业务库（绝不崩溃）
"""
from __future__ import annotations

import logging
import math
import os
import re
import sqlite3
import threading
import time
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Dict, List, Optional, Tuple

import duckdb

from config import settings

logger = logging.getLogger(__name__)


def _json_safe(value: Any) -> Any:
    if value is None:
        return None
    if isinstance(value, bool):
        return value
    if isinstance(value, float) and (math.isnan(value) or math.isinf(value)):
        return None
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, (bytes, bytearray)):
        return f"<bytes:{len(value)}>"
    try:
        import numpy as np
        if isinstance(value, np.integer):
            return int(value)
        if isinstance(value, np.floating):
            v = float(value)
            return None if (math.isnan(v) or math.isinf(v)) else v
        if isinstance(value, np.bool_):
            return bool(value)
    except Exception:
        pass
    return value


def sanitize_table_name(raw_name: str, fallback: str = "uploaded_table") -> str:
    stem = os.path.splitext(os.path.basename(raw_name or ""))[0]
    cleaned = re.sub(r"[^a-zA-Z0-9_]+", "_", stem).strip("_").lower()
    if not cleaned:
        return fallback
    if cleaned[0].isdigit():
        cleaned = f"t_{cleaned}"
    return cleaned[:48]


class DuckDBEngine:
    def __init__(self, db_path: Optional[str] = None):
        self.db_path = db_path or settings.duckdb_file
        self._profile_cache: Optional[Dict[str, Any]] = None
        self._profile_cache_ts: float = 0.0
        self._profile_lock = threading.Lock()

    @property
    def is_ready(self) -> bool:
        return os.path.exists(self.db_path) and os.path.getsize(self.db_path) > 0

    @property
    def engine_name(self) -> str:
        return "duckdb" if self.is_ready else "sqlite"

    def _connect_readonly(self) -> duckdb.DuckDBPyConnection:
        return duckdb.connect(self.db_path, read_only=True)

    def list_tables(self) -> List[str]:
        if not self.is_ready:
            return self._sqlite_list_tables()
        con = self._connect_readonly()
        try:
            rows = con.execute(
                "SELECT table_name FROM information_schema.tables "
                "WHERE table_schema = 'main' ORDER BY table_name"
            ).fetchall()
            return [r[0] for r in rows]
        finally:
            con.close()

    def get_warehouse_profile(self, max_sample_values: int = 8, cache_ttl: float = 60.0) -> Dict[str, Any]:
        """获取数仓表行数与字段概要（带 60s TTL 内存缓存，避免重复全表 COUNT 扫描 155 万行）"""
        if not self.is_ready:
            return {"engine": "sqlite", "ready": False, "tables": []}

        now = time.time()
        with self._profile_lock:
            if self._profile_cache is not None and (now - self._profile_cache_ts) < cache_ttl:
                return self._profile_cache

        con = self._connect_readonly()
        try:
            table_rows = con.execute(
                "SELECT table_name, table_type FROM information_schema.tables "
                "WHERE table_schema = 'main' ORDER BY table_name"
            ).fetchall()
            tables_info = []
            for tname, ttype in table_rows:
                row_count = con.execute(f'SELECT COUNT(*) FROM "{tname}"').fetchone()[0]
                col_rows = con.execute(
                    "SELECT column_name, data_type FROM information_schema.columns "
                    "WHERE table_schema = 'main' AND table_name = ? ORDER BY ordinal_position",
                    [tname],
                ).fetchall()
                cols = [{"name": c[0], "type": c[1]} for c in col_rows]
                tables_info.append({
                    "name": tname,
                    "type": ttype,
                    "row_count": int(row_count),
                    "columns": cols,
                })
            profile = {"engine": "duckdb", "ready": True, "path": self.db_path, "tables": tables_info}
            with self._profile_lock:
                self._profile_cache = profile
                self._profile_cache_ts = now
            return profile
        finally:
            con.close()

    def execute_query(
        self,
        sql: str,
        *,
        timeout_seconds: Optional[int] = None,
        max_rows: Optional[int] = None,
    ) -> Dict[str, Any]:
        """在只读 DuckDB（或回退 SQLite）上执行已通过 SQLGlot 校验的查询"""
        timeout = int(timeout_seconds or settings.SQL_TIMEOUT_SECONDS)
        limit = int(max_rows or settings.SQL_MAX_ROWS)

        if not self.is_ready:
            return self._sqlite_execute(sql, max_rows=limit)

        t0 = time.perf_counter()
        con = self._connect_readonly()
        interrupted = {"flag": False}

        def _abort():
            interrupted["flag"] = True
            try:
                con.interrupt()
            except Exception:
                pass

        timer = threading.Timer(timeout, _abort)
        timer.start()
        try:
            rel = con.execute(sql)
            columns = [d[0] for d in (rel.description or [])]
            fetched = rel.fetchmany(limit)
            rows = [
                {col: _json_safe(val) for col, val in zip(columns, row)}
                for row in fetched
            ]
            return {
                "ok": True,
                "engine": "duckdb",
                "columns": columns,
                "rows": rows,
                "row_count": len(rows),
                "truncated": len(rows) >= limit,
                "duration_ms": int((time.perf_counter() - t0) * 1000),
                "error": None,
            }
        except Exception as exc:
            err = f"查询超时（>{timeout}s）" if interrupted["flag"] else str(exc)
            return {
                "ok": False,
                "engine": "duckdb",
                "columns": [],
                "rows": [],
                "row_count": 0,
                "truncated": False,
                "duration_ms": int((time.perf_counter() - t0) * 1000),
                "error": err,
            }
        finally:
            timer.cancel()
            con.close()

    # ── 会话级上传文件 DuckDB 引擎 ──
    def build_session_connection(
        self,
        upload_dir: str,
        selected_files: List[str],
    ) -> Tuple[duckdb.DuckDBPyConnection, Dict[str, Any]]:
        """
        将用户选中的 CSV / Parquet / JSON / Excel / SQLite 文件注册为内存 DuckDB 表，
        返回 (conn, metadata)。metadata 含表名映射与字段画像。
        """
        import pandas as pd

        con = duckdb.connect(":memory:")
        registered: List[Dict[str, Any]] = []
        reg_errors: List[Dict[str, str]] = []
        used_names: set[str] = set()
        base_abs = os.path.abspath(upload_dir)

        def _unique_name(raw: str) -> str:
            base = sanitize_table_name(raw)
            name = base
            idx = 2
            while name in used_names:
                name = f"{base}_{idx}"
                idx += 1
            used_names.add(name)
            return name

        for fn in selected_files:
            fpath = os.path.abspath(os.path.normpath(os.path.join(base_abs, fn)))
            if os.path.commonpath([base_abs, fpath]) != base_abs or not os.path.isfile(fpath):
                continue
            ext = os.path.splitext(fn)[1].lower()
            if ext == ".pdf":
                # PDF 由专用工具处理，不注册为 SQL 表
                continue

            try:
                if ext == ".csv":
                    tname = _unique_name(fn)
                    is_utf8 = True
                    try:
                        with open(fpath, "rb") as _rf:
                            _rf.read(65536).decode("utf-8")
                    except UnicodeDecodeError:
                        is_utf8 = False
                    if is_utf8:
                        con.execute(
                            f'CREATE TABLE "{tname}" AS SELECT * FROM read_csv_auto(?, sample_size=20000, ignore_errors=true)',
                            [fpath],
                        )
                    else:
                        loaded_df = None
                        for enc in ("gb18030", "latin1"):
                            try:
                                loaded_df = pd.read_csv(fpath, encoding=enc, on_bad_lines="skip")
                                break
                            except Exception:
                                continue
                        if loaded_df is None:
                            raise ValueError("无法识别 CSV 文件编码")
                        con.register(f"_df_{tname}", loaded_df)
                        con.execute(f'CREATE TABLE "{tname}" AS SELECT * FROM "_df_{tname}"')
                    registered.append(self._profile_conn_table(con, tname, fn, "csv"))
                elif ext == ".parquet":
                    tname = _unique_name(fn)
                    con.execute(f'CREATE TABLE "{tname}" AS SELECT * FROM read_parquet(?)', [fpath])
                    registered.append(self._profile_conn_table(con, tname, fn, "parquet"))
                elif ext == ".json":
                    tname = _unique_name(fn)
                    try:
                        con.execute(f'CREATE TABLE "{tname}" AS SELECT * FROM read_json_auto(?)', [fpath])
                    except Exception:
                        df = pd.read_json(fpath)
                        con.register(f"_df_{tname}", df)
                        con.execute(f'CREATE TABLE "{tname}" AS SELECT * FROM "_df_{tname}"')
                    registered.append(self._profile_conn_table(con, tname, fn, "json"))
                elif ext in (".xlsx", ".xls"):
                    df = pd.read_excel(fpath, nrows=50000)
                    tname = _unique_name(fn)
                    con.register(f"_df_{tname}", df)
                    con.execute(f'CREATE TABLE "{tname}" AS SELECT * FROM "_df_{tname}"')
                    registered.append(self._profile_conn_table(con, tname, fn, "excel"))
                elif ext in (".sqlite", ".db"):
                    scon = sqlite3.connect(f"file:{fpath}?mode=ro", uri=True)
                    try:
                        stables = [
                            r[0]
                            for r in scon.execute(
                                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
                            ).fetchall()
                        ]
                        for st in stables[:10]:
                            df = pd.read_sql_query(f'SELECT * FROM "{st}" LIMIT 100000', scon)
                            tname = _unique_name(f"{os.path.splitext(fn)[0]}_{st}")
                            con.register(f"_df_{tname}", df)
                            con.execute(f'CREATE TABLE "{tname}" AS SELECT * FROM "_df_{tname}"')
                            registered.append(self._profile_conn_table(con, tname, f"{fn}:{st}", "sqlite"))
                    finally:
                        scon.close()
            except Exception as exc:
                logger.warning(f"注册上传文件 {fn} 到会话 DuckDB 失败: {exc}")
                reg_errors.append({"file": fn, "error": str(exc)})

        return con, {
            "tables": registered,
            "table_names": [t["table_name"] for t in registered],
            "errors": reg_errors,
        }

    def _profile_conn_table(
        self,
        con: duckdb.DuckDBPyConnection,
        tname: str,
        source_file: str,
        file_type: str,
    ) -> Dict[str, Any]:
        row_count = int(con.execute(f'SELECT COUNT(*) FROM "{tname}"').fetchone()[0])
        col_rows = con.execute(f'DESCRIBE "{tname}"').fetchall()
        columns = []
        for col_row in col_rows:
            cname, ctype = col_row[0], col_row[1]
            null_cnt = int(con.execute(f'SELECT COUNT(*) FROM "{tname}" WHERE "{cname}" IS NULL').fetchone()[0])
            null_pct = round(null_cnt * 100.0 / row_count, 1) if row_count else 0.0
            columns.append({
                "name": cname,
                "type": ctype,
                "null_pct": null_pct,
            })
        sample_rel = con.execute(f'SELECT * FROM "{tname}" LIMIT 3')
        sample_cols = [d[0] for d in sample_rel.description]
        samples = [
            {c: _json_safe(v) for c, v in zip(sample_cols, r)}
            for r in sample_rel.fetchall()
        ]
        return {
            "table_name": tname,
            "source_file": source_file,
            "file_type": file_type,
            "row_count": row_count,
            "columns": columns,
            "sample_rows": samples,
        }

    def execute_on_connection(
        self,
        con: duckdb.DuckDBPyConnection,
        sql: str,
        *,
        timeout_seconds: int = 15,
        max_rows: int = 500,
    ) -> Dict[str, Any]:
        t0 = time.perf_counter()
        interrupted = {"flag": False}

        def _abort():
            interrupted["flag"] = True
            try:
                con.interrupt()
            except Exception:
                pass

        timer = threading.Timer(timeout_seconds, _abort)
        timer.start()
        try:
            rel = con.execute(sql)
            columns = [d[0] for d in (rel.description or [])]
            fetched = rel.fetchmany(max_rows)
            rows = [{c: _json_safe(v) for c, v in zip(columns, r)} for r in fetched]
            return {
                "ok": True,
                "engine": "duckdb_session",
                "columns": columns,
                "rows": rows,
                "row_count": len(rows),
                "truncated": len(rows) >= max_rows,
                "duration_ms": int((time.perf_counter() - t0) * 1000),
                "error": None,
            }
        except Exception as exc:
            err = f"查询超时（>{timeout_seconds}s）" if interrupted["flag"] else str(exc)
            return {
                "ok": False,
                "engine": "duckdb_session",
                "columns": [],
                "rows": [],
                "row_count": 0,
                "truncated": False,
                "duration_ms": int((time.perf_counter() - t0) * 1000),
                "error": err,
            }
        finally:
            timer.cancel()

    def _sqlite_list_tables(self) -> List[str]:
        from database import engine as sa_engine
        from sqlalchemy import text

        with sa_engine.connect() as conn:
            return [r[0] for r in conn.execute(text("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"))]

    def _sqlite_execute(self, sql: str, max_rows: int = 500) -> Dict[str, Any]:
        from database import engine as sa_engine
        from sqlalchemy import text

        t0 = time.perf_counter()
        try:
            with sa_engine.connect() as conn:
                result = conn.execute(text(sql))
                columns = list(result.keys())
                raw_rows = result.fetchmany(max_rows)
                rows = [{c: _json_safe(v) for c, v in zip(columns, r)} for r in raw_rows]
                return {
                    "ok": True,
                    "engine": "sqlite",
                    "columns": columns,
                    "rows": rows,
                    "row_count": len(rows),
                    "truncated": len(rows) >= max_rows,
                    "duration_ms": int((time.perf_counter() - t0) * 1000),
                    "error": None,
                }
        except Exception as exc:
            return {
                "ok": False,
                "engine": "sqlite",
                "columns": [],
                "rows": [],
                "row_count": 0,
                "truncated": False,
                "duration_ms": int((time.perf_counter() - t0) * 1000),
                "error": str(exc),
            }


duckdb_engine = DuckDBEngine()
