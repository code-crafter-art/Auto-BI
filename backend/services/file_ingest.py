"""
文件预览、上传规范化与 PDF/OCR 抽取服务（从原 2145 行 omni_data.py 中解耦）
"""
from __future__ import annotations

import hashlib
import json
import logging
import math
import os
import re
import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Optional

from fastapi import HTTPException

from services.ocr_service import ocr_service

logger = logging.getLogger(__name__)

ALLOWED_EXTENSIONS = {".csv", ".xlsx", ".xls", ".parquet", ".sqlite", ".db", ".json", ".pdf"}
SAFE_FILENAME_RE = re.compile(r"[^\w.()\-\u4e00-\u9fff ]+", re.UNICODE)
CACHE_DIRNAME = ".omni_cache"
CACHE_VERSION = "v4"
MAX_UPLOAD_BYTES = int(os.getenv("OMNI_MAX_UPLOAD_BYTES", str(200 * 1024 * 1024)))
UPLOAD_CHUNK_BYTES = int(os.getenv("OMNI_UPLOAD_CHUNK_BYTES", str(1024 * 1024)))
PDF_MAX_PAGES = min(30, int(os.getenv("OMNI_PDF_MAX_PAGES", "30")))
PDF_MAX_CHARS = int(os.getenv("OMNI_PDF_MAX_CHARS", "20000"))
PDF_PREVIEW_CHARS = int(os.getenv("OMNI_PDF_PREVIEW_CHARS", "8000"))


def resolve_under(base_dir: str, filename: str) -> str:
    base = os.path.abspath(base_dir)
    path = os.path.abspath(os.path.normpath(os.path.join(base, filename)))
    if os.path.commonpath([base, path]) != base:
        raise HTTPException(status_code=400, detail="非法路径")
    return path


def safe_upload_name(filename: Optional[str], fallback_ext: str) -> str:
    basename = os.path.basename(filename or "")
    stem, ext = os.path.splitext(basename)
    ext = (ext or fallback_ext).lower()
    stem = SAFE_FILENAME_RE.sub("_", stem).strip(" ._")[:80] or "data"
    return f"{stem}{ext}"


def json_safe_value(value):
    if value is None:
        return None
    if isinstance(value, float) and (math.isnan(value) or math.isinf(value)):
        return None
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return float(value)
    try:
        import numpy as np
        import pandas as pd

        if pd.isna(value):
            return None
        if isinstance(value, np.generic):
            return value.item()
    except Exception:
        pass
    return value


def rows_to_json_safe(rows: list[dict]) -> list[dict]:
    return [{k: json_safe_value(v) for k, v in row.items()} for row in rows]


def _cache_path(upload_dir: str, filename: str) -> str:
    cdir = os.path.join(upload_dir, CACHE_DIRNAME)
    os.makedirs(cdir, exist_ok=True)
    digest = hashlib.sha256(filename.encode("utf-8")).hexdigest()
    return os.path.join(cdir, f"{digest}.json")


def _file_meta(path: str, filename: str) -> dict:
    st = os.stat(path)
    return {"version": CACHE_VERSION, "filename": filename, "size": st.st_size, "mtime_ns": st.st_mtime_ns}


def delete_file_cache(upload_dir: str, filename: str) -> None:
    try:
        p = _cache_path(upload_dir, filename)
        if os.path.exists(p):
            os.remove(p)
    except OSError:
        pass


def build_file_preview(upload_dir: str, filename: str, row_limit: int = 200) -> dict:
    path = resolve_under(upload_dir, filename)
    if not os.path.exists(path):
        raise HTTPException(status_code=404, detail="文件不存在")

    ext = os.path.splitext(filename)[1].lower()
    if ext in {".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp", ".bmp"}:
        return {"kind": "image", "columns": [], "rows": [], "imageUrl": f"/api/omni/generated/{filename}"}

    cache_p = _cache_path(upload_dir, filename)
    meta = _file_meta(path, filename)
    if os.path.exists(cache_p):
        try:
            with open(cache_p, "r", encoding="utf-8") as f:
                cached = json.load(f)
            if cached.get("meta") == meta and cached.get("preview"):
                return cached["preview"]
        except Exception:
            pass

    preview = _compute_preview(path, filename, ext, row_limit)
    # 避免缓存缺失依赖或解析失败的临时提示
    msg = str(preview.get("message") or "")
    skip_cache = "未安装" in msg or "无法打开" in msg or "无法解析" in msg
    if not skip_cache:
        tmp_p = f"{cache_p}.{uuid.uuid4().hex[:6]}.tmp"
        try:
            with open(tmp_p, "w", encoding="utf-8") as f:
                json.dump({"meta": meta, "preview": preview}, f, ensure_ascii=False)
            os.replace(tmp_p, cache_p)
        except Exception:
            try:
                if os.path.exists(tmp_p):
                    os.remove(tmp_p)
            except OSError:
                pass
    return preview


def _compute_preview(path: str, filename: str, ext: str, row_limit: int) -> dict:
    import pandas as pd

    if os.path.getsize(path) == 0:
        return {"kind": "table", "columns": [], "rows": [], "shape": [0, 0], "dtypes": {}, "message": "空文件（0 字节）"}

    try:
        if ext == ".csv":
            last_err = None
            for enc in ("utf-8-sig", "utf-8", "gb18030", "latin1"):
                try:
                    df = pd.read_csv(path, nrows=row_limit, encoding=enc)
                    out = _df_preview(df, row_limit)
                    if enc not in ("utf-8-sig", "utf-8"):
                        out["message"] = f"{out['message']}（按 {enc} 编码解析）"
                    return out
                except UnicodeDecodeError as exc:
                    last_err = exc
                    continue
                except pd.errors.EmptyDataError:
                    return {"kind": "table", "columns": [], "rows": [], "shape": [0, 0], "dtypes": {}, "message": "CSV 文件不包含有效表头"}
                except pd.errors.ParserError:
                    try:
                        df = pd.read_csv(path, nrows=row_limit, encoding=enc, on_bad_lines="skip")
                        out = _df_preview(df, row_limit)
                        out["message"] = f"CSV 存在异常行，已跳过坏行并预览前 {len(df)} 行"
                        return out
                    except Exception as inner_exc:
                        return {"kind": "download", "columns": [], "rows": [], "message": f"CSV 格式异常，无法在线预览：{inner_exc}"}
            return {"kind": "download", "columns": [], "rows": [], "message": f"无法识别 CSV 编码：{last_err}"}
        if ext == ".parquet":
            df = pd.read_parquet(path).head(row_limit)
            return _df_preview(df, row_limit)
        if ext in {".xlsx", ".xls"}:
            from openpyxl import load_workbook

            if ext == ".xlsx":
                wb = load_workbook(path, read_only=True, data_only=True)
                try:
                    sheet = wb.active
                    it = sheet.iter_rows(max_row=row_limit + 1, values_only=True)
                    header = next(it, None)
                    if not header:
                        return {"kind": "table", "columns": [], "rows": [], "shape": [0, 0], "dtypes": {}, "message": "空工作表"}
                    cols = [str(v).strip() if v not in (None, "") else f"col_{i+1}" for i, v in enumerate(header)]
                    recs = [{c: json_safe_value(vals[i] if i < len(vals) else None) for i, c in enumerate(cols)} for vals in it]
                    return {
                        "kind": "table",
                        "columns": cols,
                        "rows": recs,
                        "shape": [len(recs), len(cols)],
                        "dtypes": {c: "auto" for c in cols},
                        "message": f"工作表 {sheet.title} 前 {len(recs)} 行",
                    }
                finally:
                    wb.close()
            df = pd.read_excel(path, nrows=row_limit)
            return _df_preview(df, row_limit)
        if ext == ".json":
            try:
                df = next(pd.read_json(path, lines=True, chunksize=row_limit)).head(row_limit)
            except Exception:
                df = pd.read_json(path).head(row_limit)
            return _df_preview(df, row_limit)
        if ext in {".sqlite", ".db"}:
            import sqlite3

            with sqlite3.connect(f"file:{path}?mode=ro", uri=True) as con:
                tables = [r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")]
                if not tables:
                    return {"kind": "table", "columns": [], "rows": [], "shape": [0, 0], "message": "空数据库"}
                df = pd.read_sql_query(f'SELECT * FROM "{tables[0]}" LIMIT {row_limit}', con)
            out = _df_preview(df, row_limit)
            out["message"] = f"表 {tables[0]}（共 {len(tables)} 张表）前 {len(df)} 行"
            return out
        if ext == ".pdf":
            return extract_pdf_preview(path, filename)
        return {"kind": "download", "columns": [], "rows": [], "message": f"暂不支持在线预览 {ext} 文件，请下载查看。"}
    except Exception as exc:
        logger.warning(f"[Preview] Failed to preview {filename}: {exc}")
        return {"kind": "download", "columns": [], "rows": [], "message": f"文件无法解析或格式已损坏（{type(exc).__name__}），请检查后重新上传或下载查看。"}


def _df_preview(df, row_limit: int) -> dict:
    return {
        "kind": "table",
        "columns": [str(c) for c in df.columns],
        "rows": rows_to_json_safe(df.to_dict(orient="records")),
        "shape": list(df.shape),
        "dtypes": {str(c): str(d) for c, d in df.dtypes.items()},
        "message": f"前 {len(df)} 行" if len(df) < row_limit else f"前 {row_limit} 行（完整数据请下载）",
    }


def extract_pdf_preview(path: str, filename: str) -> dict:
    try:
        import pymupdf as fitz
    except ImportError:
        try:
            import fitz
        except ImportError:
            return {
                "kind": "pdf",
                "columns": [], "rows": [], "shape": None, "dtypes": {},
                "text": "",
                "pageCount": 0, "pagesRead": 0, "truncated": False, "tables": [], "usedOcr": False,
                "message": "当前环境未安装 PyMuPDF (fitz)，暂无法在线预览 PDF 文本。",
            }

    try:
        doc = fitz.open(path)
    except Exception as exc:
        return {
            "kind": "pdf",
            "columns": [], "rows": [], "shape": None, "dtypes": {},
            "text": "",
            "pageCount": 0, "pagesRead": 0, "truncated": False, "tables": [], "usedOcr": False,
            "message": f"PDF 文件无法打开或已损坏：{type(exc).__name__}",
        }
    used_ocr = False
    tables = []
    texts = []
    try:
        page_count = doc.page_count
        pages_read = min(PDF_MAX_PAGES, page_count)
        for i in range(pages_read):
            page = doc.load_page(i)
            t = (page.get_text("text", sort=True) or "").strip()
            if t:
                texts.append(t)
            try:
                found = page.find_tables()
                if found and found.tables:
                    for ti, tbl in enumerate(found.tables):
                        df = tbl.to_pandas()
                        tables.append({
                            "page": i + 1, "table_index": ti,
                            "headers": df.columns.tolist(), "data": df.values.tolist(),
                        })
            except Exception:
                pass
        full_text = "\n\n".join(texts)[:PDF_MAX_CHARS]
        if not full_text.strip() and ocr_service.available:
            ocr_res = ocr_service.extract_pdf_with_ocr(path, pages_read)
            full_text = ocr_res.get("text") or ""
            used_ocr = True
        return {
            "kind": "pdf",
            "columns": [], "rows": [], "shape": None, "dtypes": {},
            "text": full_text[:PDF_PREVIEW_CHARS],
            "pageCount": page_count, "pagesRead": pages_read,
            "truncated": page_count > pages_read or len(full_text) > PDF_PREVIEW_CHARS,
            "tables": tables,
            "usedOcr": used_ocr,
            "message": f"PDF 共 {page_count} 页，读取前 {pages_read} 页" + ("（已启用 OCR）" if used_ocr else ""),
        }
    finally:
        doc.close()
