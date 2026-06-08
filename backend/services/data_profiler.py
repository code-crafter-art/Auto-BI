"""
数据画像服务 (Database Profiler)
启动时自动搜集数据库元数据：表行数、列枚举值、空值率等
兼容 SQLite 和 MySQL 双引擎，缓存后注入 Text2SQL prompt
"""
import logging
from sqlalchemy import text, inspect
from database import engine

logger = logging.getLogger(__name__)

IGNORED_TABLES = {"user", "users", "alembic_version", "sqlite_sequence"}

class DataProfiler:
    def __init__(self):
        self._profile_text: str = ""
        self._ready = False
        self._is_sqlite = False

    def profile(self):
        try:
            self._is_sqlite = "sqlite" in str(engine.url)
            lines = []
            table_names = self._get_table_names()

            for table in table_names:
                if table in IGNORED_TABLES:
                    continue

                row_count = self._get_row_count(table)
                lines.append(f"- **{table}**: {row_count:,} 行")

                cols = self._get_columns(table)
                for col in cols:
                    extra = ""
                    raw_type = col["type"].upper()

                    if any(t in raw_type for t in ("CHAR", "TEXT", "VARCHAR")):
                        distinct_vals = self._get_distinct_values(table, col["name"])
                        if distinct_vals is not None:
                            extra = f" 枚举值: {distinct_vals}"
                        null_pct = self._get_null_percentage(table, col["name"])
                        if null_pct > 0:
                            extra += f"  {null_pct:.1f}% 为 NULL"
                    elif any(t in raw_type for t in ("DATE", "DATETIME", "TIMESTAMP")):
                        dr = self._get_date_range(table, col["name"])
                        if dr:
                            extra = f" 范围: {dr}"

                    null_flag = " NULL" if col.get("nullable", True) else " NOT NULL"
                    lines.append(f"  - `{col['name']}` ({col['type']}{null_flag}){extra}")

            self._profile_text = "\n".join(lines)
            self._ready = True
            logger.info(f"数据画像完成，共分析 {len(table_names)} 张表")
        except Exception as e:
            logger.warning(f"数据画像失败 (非致命): {e}")
            self._profile_text = "（数据画像不可用）"
            self._ready = True

    def get_profile_text(self) -> str:
        if not self._ready:
            return "（数据画像未就绪）"
        return f"📊 数据库画像:\n{self._profile_text}"

    def _get_table_names(self):
        if self._is_sqlite:
            with engine.connect() as conn:
                result = conn.execute(
                    text("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")
                )
                return [row[0] for row in result]
        else:
            with engine.connect() as conn:
                result = conn.execute(text(
                    "SELECT table_name FROM information_schema.tables "
                    "WHERE table_schema = DATABASE() AND table_type = 'BASE TABLE'"
                ))
                return [row[0] for row in result]

    def _get_row_count(self, table: str) -> int:
        with engine.connect() as conn:
            result = conn.execute(text(f'SELECT COUNT(*) FROM "{table}"'))
            return result.scalar() or 0

    def _get_columns(self, table: str):
        if self._is_sqlite:
            with engine.connect() as conn:
                result = conn.execute(text(f'PRAGMA table_info("{table}")'))
                return [
                    {"name": row[1], "type": row[2] or "TEXT", "nullable": not row[3]}
                    for row in result
                ]
        else:
            with engine.connect() as conn:
                result = conn.execute(text(
                    "SELECT column_name, column_type, is_nullable "
                    "FROM information_schema.columns "
                    "WHERE table_schema = DATABASE() AND table_name = :t",
                    {"t": table}
                ))
                return [
                    {"name": row[0], "type": row[1], "nullable": row[2] == "YES"}
                    for row in result
                ]

    def _q(self, col: str) -> str:
        return f'"{col}"'

    def _get_distinct_values(self, table: str, column: str):
        try:
            q = self._q
            with engine.connect() as conn:
                result = conn.execute(text(
                    f"SELECT DISTINCT {q(column)} FROM {q(table)} "
                    f"WHERE {q(column)} IS NOT NULL LIMIT 21"
                ))
                vals = [str(row[0]) for row in result if row[0] is not None]
                if len(vals) > 20 or len(vals) == 0:
                    return None
                return sorted(vals)
        except Exception:
            return None

    def _get_null_percentage(self, table: str, column: str) -> float:
        try:
            q = self._q
            with engine.connect() as conn:
                result = conn.execute(text(
                    f"SELECT 100.0 * COUNT(*) / NULLIF((SELECT COUNT(*) FROM {q(table)}), 0) "
                    f"FROM {q(table)} WHERE {q(column)} IS NULL"
                ))
                val = result.scalar()
                return round(val or 0, 1)
        except Exception:
            return 0.0

    def _get_date_range(self, table: str, column: str):
        try:
            q = self._q
            with engine.connect() as conn:
                result = conn.execute(text(
                    f"SELECT MIN({q(column)}), MAX({q(column)}) FROM {q(table)} "
                    f"WHERE {q(column)} IS NOT NULL"
                ))
                row = result.one()
                if row[0] and row[1]:
                    return f"{row[0]} ~ {row[1]}"
                return None
        except Exception:
            return None


data_profiler = DataProfiler()
