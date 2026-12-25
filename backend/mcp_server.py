"""
Auto-BI FastMCP Server

将 Auto-BI 的语义层、DuckDB 安全数仓查询、Hybrid RAG 指标检索暴露为标准 MCP
（同时支持 Tools + Resources + Prompts），可直接挂载至 Antigravity / Cursor / Claude Desktop：

启动方式 (stdio):
    python mcp_server.py

启动方式 (HTTP):
    python mcp_server.py --transport streamable-http --port 8088
"""
from __future__ import annotations

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from fastmcp import FastMCP

from config import settings
from services.duckdb_engine import duckdb_engine
from services.rag_service import rag_service
from services.semantic_layer import semantic_layer
from services.sql_guardrail import validate_and_rewrite_sql

mcp = FastMCP("auto-bi-analytics")


@mcp.tool()
def list_datasets() -> str:
    """列出 Auto-BI 数仓中的所有表/视图、行数以及引擎信息。"""
    profile = duckdb_engine.get_warehouse_profile()
    return json.dumps(profile, ensure_ascii=False, indent=2)


@mcp.tool()
def describe_semantic_metrics() -> str:
    """获取 YAML 语义层定义的全部认证业务指标口径与表关系。"""
    return json.dumps(semantic_layer.get_full_overview(), ensure_ascii=False, indent=2)


@mcp.tool()
async def search_metric_playbook(query: str, top_k: int = 3) -> str:
    """通过混合检索 (BM25 + Dense + RRF) 查找最匹配的认证业务指标或分析方法。"""
    res = await rag_service.hybrid_retrieve(query, top_k=max(1, min(top_k, 8)))
    return json.dumps(res, ensure_ascii=False, default=str, indent=2)


@mcp.tool()
def query_warehouse_sql(sql: str, max_rows: int = 100) -> str:
    """在 Auto-BI DuckDB 数仓上执行只读 SQL 查询（经过 SQLGlot AST 安全护栏校验）。"""
    available = duckdb_engine.list_tables()
    cap = max(1, min(int(max_rows or 100), settings.SQL_MAX_ROWS))
    guard = validate_and_rewrite_sql(
        sql,
        read_dialect=duckdb_engine.engine_name,
        target_dialect=duckdb_engine.engine_name,
        allowed_tables=available or None,
        max_rows=cap,
    )
    if not guard.ok:
        return json.dumps({"ok": False, "blocked_by_guardrail": True, "errors": guard.errors}, ensure_ascii=False)
    exec_res = duckdb_engine.execute_query(guard.sql, max_rows=cap)
    exec_res["sql_executed"] = guard.sql
    exec_res["warnings"] = guard.warnings
    return json.dumps(exec_res, ensure_ascii=False, default=str)


@mcp.resource("autobi://semantic/overview")
def semantic_overview_resource() -> str:
    """以只读 MCP Resource 暴露语义层全览（表结构 + 认证指标）。"""
    return json.dumps(semantic_layer.get_full_overview(), ensure_ascii=False, indent=2)


@mcp.prompt("analyze_olist_metric")
def analyze_olist_metric_prompt(question: str) -> str:
    """引导外部 Agent 先查语义口径再写只读 DuckDB SQL。"""
    return (
        f"请分析如下 Olist 电商业务问题：{question}\n\n"
        "执行步骤：\n"
        "1. 先调用 `search_metric_playbook` 检索认证指标口径；\n"
        "2. 按需调用 `list_datasets` 确认表名与行数；\n"
        "3. 生成单条只读 DuckDB SQL 并通过 `query_warehouse_sql` 执行；\n"
        "4. 基于真实返回数据给出结论、关键数字与业务建议。"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Auto-BI FastMCP Server")
    parser.add_argument("--transport", default="stdio", choices=["stdio", "streamable-http", "sse"])
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8088)
    args = parser.parse_args()
    if args.transport == "stdio":
        mcp.run()
    else:
        mcp.run(transport=args.transport, host=args.host, port=args.port)
