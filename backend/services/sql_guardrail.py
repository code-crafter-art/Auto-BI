"""
SQLGlot AST 安全护栏与方言转译中间件

核心职责：
1. 强制单语句解析（拦截堆叠注入）
2. 严格只读 AST 白名单（仅允许 SELECT / UNION / INTERSECT / EXCEPT + CTE）
3. 拦截危险函数与表函数（read_csv/read_parquet/glob/getenv/sqlite_scan 等）
4. 可选表名白名单校验（自动排除 CTE 别名）
5. 安全注入 / 收紧 LIMIT（防止拉爆内存）
6. 可选方言自动转译（如 sqlite / mysql → duckdb）
"""
from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from typing import Iterable, Optional, Set

import sqlglot
from sqlglot import exp

logger = logging.getLogger(__name__)

# 允许的顶层 AST 类型
_ALLOWED_ROOT_TYPES = (exp.Select, exp.Union, exp.Intersect, exp.Except, exp.Subquery)

# 全树禁止出现的写操作 / DDL / 管理节点
_FORBIDDEN_EXPRESSION_TYPES = tuple(
    t
    for name in (
        "Insert", "Update", "Delete", "Drop", "Alter", "AlterTable", "Create",
        "TruncateTable", "Merge", "Replace", "Command", "Pragma", "Attach",
        "Detach", "Copy", "Export", "Grant", "Revoke", "Set", "Use", "Show",
        "Describe", "Kill", "Call", "LoadData", "Transaction", "Commit", "Rollback",
        "Into",
    )
    if (t := getattr(exp, name, None)) is not None
)

# 禁止 LLM 直接通过 DuckDB 表函数读宿主机文件或环境变量
_FORBIDDEN_FUNCTIONS = {
    "read_csv", "read_csv_auto", "read_parquet", "read_json", "read_json_auto",
    "read_ndjson", "read_ndjson_auto", "read_text", "read_blob", "glob",
    "getenv", "current_setting", "sqlite_scan", "sqlite_attach", "postgres_scan",
    "mysql_scan", "excel_scan", "st_read", "sniff_csv", "duckdb_settings",
    "pragma_database_list", "pragma_table_info", "load_extension",
}

_FORBIDDEN_RAW_PATTERNS = re.compile(
    r"\b(ATTACH|DETACH|COPY\s+.*?\s+(TO|FROM)|PRAGMA|INSTALL\s+\w+|LOAD\s+\w+|EXPORT\s+DATABASE|IMPORT\s+DATABASE|CHECKPOINT)\b",
    re.IGNORECASE,
)


@dataclass
class GuardrailResult:
    ok: bool
    sql: str
    original_sql: str
    tables_used: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    limit_applied: Optional[int] = None


def strip_sql_fences(raw_sql: str) -> str:
    """清理模型输出中可能残留的 markdown 代码块标记"""
    text = (raw_sql or "").strip()
    match = re.search(r"```(?:sql|duckdb|sqlite|mysql)?\s*\n(.*?)```", text, re.DOTALL | re.IGNORECASE)
    if match:
        text = match.group(1).strip()
    else:
        text = re.sub(r"^```(?:sql|duckdb|sqlite|mysql)?", "", text, flags=re.IGNORECASE).strip()
        text = re.sub(r"```$", "", text).strip()
    # 修复偶发 `table.column` 错误反引号
    text = re.sub(r"`(\w+)\.(\w+)`", r"\1.\2", text)
    return text.strip().rstrip(";").strip()


def validate_and_rewrite_sql(
    raw_sql: str,
    *,
    read_dialect: str = "duckdb",
    target_dialect: str = "duckdb",
    allowed_tables: Optional[Iterable[str]] = None,
    max_rows: int = 500,
) -> GuardrailResult:
    """
    校验并改写 LLM 生成的 SQL。
    绝不抛异常到业务层，所有拦截原因写入 GuardrailResult.errors。
    """
    cleaned = strip_sql_fences(raw_sql)
    if not cleaned:
        return GuardrailResult(ok=False, sql="", original_sql=raw_sql, errors=["SQL 为空"])

    # 1. 原始危险关键词预检（捕获 sqlglot 可能作为 Command 吞掉的方言语句）
    raw_hit = _FORBIDDEN_RAW_PATTERNS.search(cleaned)
    if raw_hit:
        # 跳过字符串字面量里的误报，先由 AST 兜底确认；若是明显语句头直接拒绝
        first_token = cleaned.lstrip().split(None, 1)[0].upper() if cleaned.strip() else ""
        if first_token in {"ATTACH", "DETACH", "COPY", "PRAGMA", "INSTALL", "LOAD", "EXPORT", "IMPORT", "CHECKPOINT"}:
            return GuardrailResult(
                ok=False,
                sql="",
                original_sql=raw_sql,
                errors=[f"安全拦截：禁止执行管理/文件语句 {first_token}"],
            )

    # 2. 解析 AST（拒绝多语句堆叠注入）
    try:
        expressions = [e for e in sqlglot.parse(cleaned, read=read_dialect) if e is not None]
    except Exception as exc:
        # 容错尝试 sqlite / mysql 方言读取后转译到目标方言
        parsed_fallback = None
        for alt in ("sqlite", "mysql", "postgres"):
            if alt == read_dialect:
                continue
            try:
                candidate = [e for e in sqlglot.parse(cleaned, read=alt) if e is not None]
                if candidate:
                    parsed_fallback = (alt, candidate)
                    break
            except Exception:
                continue
        if not parsed_fallback:
            return GuardrailResult(
                ok=False,
                sql="",
                original_sql=raw_sql,
                errors=[f"SQL 语法解析失败: {exc}"],
            )
        read_dialect, expressions = parsed_fallback

    if len(expressions) != 1:
        return GuardrailResult(
            ok=False,
            sql="",
            original_sql=raw_sql,
            errors=[f"安全拦截：仅允许单条只读查询，检测到 {len(expressions)} 条语句"],
        )

    tree = expressions[0]
    warnings: list[str] = []

    # 3. 顶层表达式必须是只读查询
    if not isinstance(tree, _ALLOWED_ROOT_TYPES):
        return GuardrailResult(
            ok=False,
            sql="",
            original_sql=raw_sql,
            errors=[f"安全拦截：仅允许 SELECT/WITH 只读查询，拒绝 {type(tree).__name__}"],
        )

    # 4. 扫描整棵 AST，阻止子查询/CTE 内夹带写操作或管理命令
    for node in tree.walk():
        if _FORBIDDEN_EXPRESSION_TYPES and isinstance(node, _FORBIDDEN_EXPRESSION_TYPES):
            return GuardrailResult(
                ok=False,
                sql="",
                original_sql=raw_sql,
                errors=[f"安全拦截：查询包含禁止的 {type(node).__name__} 操作"],
            )
        if isinstance(node, exp.Anonymous):
            fn_name = (node.name or "").lower()
            if fn_name in _FORBIDDEN_FUNCTIONS:
                return GuardrailResult(
                    ok=False,
                    sql="",
                    original_sql=raw_sql,
                    errors=[f"安全拦截：禁止调用敏感函数 {fn_name}()"],
                )
        if isinstance(node, exp.Func):
            sql_fn = (node.sql_name() or "").lower()
            if sql_fn in _FORBIDDEN_FUNCTIONS:
                return GuardrailResult(
                    ok=False,
                    sql="",
                    original_sql=raw_sql,
                    errors=[f"安全拦截：禁止调用敏感函数 {sql_fn}()"],
                )

    # 5. 提取物理表名并校验白名单（排除 CTE 别名）
    cte_names: Set[str] = {
        cte.alias.lower()
        for cte in tree.find_all(exp.CTE)
        if cte.alias
    }
    tables_used: list[str] = []
    seen_tables: Set[str] = set()
    for tbl in tree.find_all(exp.Table):
        name = (tbl.name or "").strip()
        if not name:
            continue
        lname = name.lower()
        if lname in cte_names:
            continue
        if lname not in seen_tables:
            seen_tables.add(lname)
            tables_used.append(name)

    if allowed_tables is not None:
        allow_lower = {t.lower() for t in allowed_tables}
        disallowed = [t for t in tables_used if t.lower() not in allow_lower]
        if disallowed:
            return GuardrailResult(
                ok=False,
                sql="",
                original_sql=raw_sql,
                tables_used=tables_used,
                errors=[
                    f"表名不在允许范围内: {', '.join(disallowed)}。"
                    f"可用表: {', '.join(sorted(allowed_tables))}"
                ],
            )

    # 6. 安全注入 / 收紧 LIMIT（防止拉爆内存）
    limit_applied: Optional[int] = None
    if max_rows and max_rows > 0:
        existing_limit = tree.args.get("limit")
        if existing_limit is None:
            tree = tree.limit(max_rows)
            limit_applied = max_rows
        else:
            try:
                limit_val = int(existing_limit.expression.name)
                if limit_val > max_rows:
                    tree = tree.limit(max_rows)
                    limit_applied = max_rows
                    warnings.append(f"原 LIMIT {limit_val} 已收紧至安全上限 {max_rows}")
                else:
                    limit_applied = limit_val
            except Exception:
                pass

    # 7. 输出目标方言 SQL
    if read_dialect != target_dialect:
        warnings.append(f"已自动从 {read_dialect} 方言转译为 {target_dialect}")

    try:
        safe_sql = tree.sql(dialect=target_dialect)
    except Exception as exc:
        return GuardrailResult(
            ok=False,
            sql="",
            original_sql=raw_sql,
            tables_used=tables_used,
            errors=[f"SQL 方言转译失败 ({target_dialect}): {exc}"],
        )

    return GuardrailResult(
        ok=True,
        sql=safe_sql,
        original_sql=raw_sql,
        tables_used=tables_used,
        warnings=warnings,
        limit_applied=limit_applied,
    )
