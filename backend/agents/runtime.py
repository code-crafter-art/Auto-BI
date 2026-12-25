"""
Auto-BI v3 统一 LangGraph 1.0+ Agent 运行时

替代旧版 4 套重叠架构（graph.py 线性图 + react_node.py + agents/core/* + workspace_react.py + multi_agent_react.py）：
1. Supervisor 路由 + 歧义澄清 interrupt() (HITL)
2. SQL Analytics Subgraph：语义层动态 Schema Linking → Hybrid RAG + Rerank → Pydantic 结构化 SQL → SQLGlot AST 护栏 → DuckDB 只读执行（自愈 ≤ 3 次）
3. Deep Analysis Parallel Fan-out：LangGraph Send API 并行跑 2-4 个正交归因子查询 → 汇总报告
4. File/Python Agent Subgraph：上传文件自动注册 DuckDB + 原生 Tool Calling 循环（profile / query_duckdb / extract_pdf / run_python_sandbox / web_search[显式开启]），并带无 tool_calls 模型兼容兜底
5. AsyncSqliteSaver Checkpointer：支持多轮会话持久化、interrupt 暂停/resume 恢复
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import re
import time
from typing import Any, Dict, List, Optional

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_core.tools import tool
from langgraph.graph import END, StateGraph
from langgraph.types import Command, Send, interrupt

from agents.llm_setup import MockLLM, ainvoke_structured, get_llm
from agents.schemas import (
    ChartBindingSpec,
    ChartSpec,
    InsightReport,
    RouteDecision,
    SQLGenerationOutput,
)
from agents.state import AgentState, SubTaskResult, TraceEvent
from config import settings
from services.code_sandbox import execute_code as sandbox_execute
from services.duckdb_engine import duckdb_engine
from services.rag_service import rag_service
from services.semantic_layer import semantic_layer
from services.sql_guardrail import validate_and_rewrite_sql

logger = logging.getLogger(__name__)

MAX_SQL_ATTEMPTS = 3
MAX_FILE_TOOL_TURNS = 6


def _extract_tokens(msg: Any) -> int:
    meta = getattr(msg, "response_metadata", None) or {}
    usage = meta.get("token_usage") or meta.get("usage") or {}
    if isinstance(usage, dict) and usage.get("total_tokens"):
        return int(usage["total_tokens"])
    um = getattr(msg, "usage_metadata", None) or {}
    if isinstance(um, dict) and um.get("total_tokens"):
        return int(um["total_tokens"])
    return 0


def _format_history(history: List[Dict[str, Any]]) -> str:
    if not history:
        return ""
    lines = []
    for h in history[-4:]:
        role = "用户" if h.get("role") == "user" else "助手"
        content = (h.get("query") or h.get("content") or h.get("insights") or "")[:240]
        lines.append(f"[{role}] {content}")
        if h.get("sql_query"):
            lines.append(f"  SQL: {str(h['sql_query'])[:240]}")
    return "\n".join(lines)


def _to_number(v: Any) -> Optional[float]:
    if isinstance(v, bool) or v is None:
        return None
    if isinstance(v, (int, float)):
        return float(v)
    try:
        return float(str(v).replace(",", "").strip())
    except Exception:
        return None


def _bind_chart_spec(spec: ChartBindingSpec, rows: List[Dict[str, Any]], columns: List[str]) -> Optional[Dict[str, Any]]:
    """根据 LLM 指定的列名，直接从真实 DuckDB 返回结果填充 ECharts 配置，彻底杜绝数值幻觉。"""
    if not rows or not columns:
        return None
    col_map = {c.lower(): c for c in columns}
    x_col = col_map.get(spec.x_col.lower())
    if not x_col:
        return None
    valid_y = [col_map[yc.lower()] for yc in spec.y_cols if yc.lower() in col_map and col_map[yc.lower()] != x_col]
    if not valid_y:
        return None
    cap = max(2, min(int(spec.max_items or 20), 40))
    sliced = rows[:cap]

    if spec.type == "pie":
        yc = valid_y[0]
        pie_data = [
            {"name": str(r.get(x_col) if r.get(x_col) is not None else "未知"), "value": _to_number(r.get(yc)) or 0}
            for r in sliced[:8]
        ]
        return {"type": "pie", "title": spec.title, "series": [{"name": yc, "type": "pie", "data": pie_data}]}

    x_data = [str(r.get(x_col) if r.get(x_col) is not None else "null") for r in sliced]
    series = []
    for idx, yc in enumerate(valid_y[:2]):
        s_name = spec.series_names[idx] if idx < len(spec.series_names) and spec.series_names[idx] else yc
        series.append({
            "name": s_name,
            "type": "line" if spec.type == "area" else spec.type,
            "data": [_to_number(r.get(yc)) for r in sliced],
            **({"areaStyle": {"opacity": 0.14}} if spec.type == "area" else {}),
            **({"yAxisIndex": idx} if len(valid_y) > 1 and idx == 1 else {}),
        })
    return {
        "type": spec.type,
        "title": spec.title,
        "xAxis": {"type": "category", "data": x_data},
        "series": series,
    }


def _auto_build_chart_from_rows(rows: List[Dict[str, Any]], columns: List[str], pref: str = "auto", title: str = "") -> List[Dict[str, Any]]:
    """无 LLM 图表规范时，从 DuckDB 结果确定性推导 1 张最匹配的 ECharts 图表。"""
    if not rows or len(columns) < 2:
        return []
    sample = rows[:20]
    num_cols = []
    for c in columns:
        vals = [r.get(c) for r in sample if r.get(c) is not None]
        if vals and all(_to_number(v) is not None for v in vals):
            num_cols.append(c)
    if not num_cols:
        return []
    x_col = next((c for c in columns if c not in num_cols), columns[0])
    y_col = next((c for c in num_cols if c != x_col), None)
    if not y_col:
        return []

    xl = x_col.lower()
    is_time = any(k in xl for k in ("month", "date", "day", "year", "week", "quarter", "ym", "月", "日", "时间"))
    chart_type = pref if pref in {"bar", "line", "area", "pie"} else ("line" if is_time else ("pie" if len(rows) <= 6 and "share" in y_col.lower() else "bar"))
    spec = ChartBindingSpec(
        type=chart_type,  # type: ignore[arg-type]
        title=title or f"{y_col} · {x_col}",
        x_col=x_col,
        y_cols=[y_col],
        max_items=24 if is_time else 15,
    )
    bound = _bind_chart_spec(spec, rows, columns)
    return [bound] if bound else []


def _extract_python_code(text: str) -> str:
    blocks = re.findall(r"<python_code_block>\s*(.*?)\s*</python_code_block>", text, re.DOTALL)
    if blocks:
        return blocks[-1].strip()
    fenced = re.findall(r"```(?:python|py)\s*\n(.*?)```", text, re.DOTALL | re.IGNORECASE)
    if fenced:
        return fenced[-1].strip()
    return ""


# ─────────────────────────────────────────────
# 1. Supervisor Router Node
# ─────────────────────────────────────────────
async def router_node(state: AgentState) -> Dict[str, Any]:
    t0 = time.perf_counter()
    query = (state.get("query") or "").strip()
    workspace_mode = (state.get("workspace_mode") or "auto").lower()
    selected_files = state.get("selected_files") or []
    clarification_answer = state.get("clarification_answer")
    already_clarified = bool(state.get("clarified"))
    # 若 clarify_node 已经拼接过，避免二次重复拼接
    if clarification_answer and not already_clarified:
        effective_query = f"{query}\n（用户补充说明：{clarification_answer}）"
    else:
        effective_query = query

    # 快速显式模式路由（省一次 LLM 延迟且确定性高）
    if workspace_mode == "file" or (workspace_mode == "auto" and selected_files):
        # 仅在纯问候时走闲聊
        if query.lower() in {"你好", "hi", "hello", "嗨", "在吗"}:
            return {
                "intent": "chit_chat",
                "routing_reasoning": "简单问候",
                "trace_events": [{
                    "iteration": 1, "step": "router", "role": "规划师", "action": "plan",
                    "thought": "识别为闲聊问候，无需触发分析引擎。", "status": "ok",
                    "duration_ms": int((time.perf_counter() - t0) * 1000), "tokens": 0,
                }],
            }
        intent = "file_analysis"
        reasoning = f"已选择 {len(selected_files)} 个工作区文件，进入原生 Tool Calling 文件/Python 分析流"
        return {
            "intent": intent,
            "routing_reasoning": reasoning,
            "trace_events": [{
                "iteration": 1, "step": "router", "role": "规划师", "action": "plan",
                "thought": reasoning, "status": "ok",
                "duration_ms": int((time.perf_counter() - t0) * 1000), "tokens": 0,
                "observation": {"mode": workspace_mode, "files": selected_files},
            }],
        }

    # 如果用户强制指定深度归因或数仓查询，仍然通过轻量路由识别是否需要拆题 / 澄清
    history_block = _format_history(state.get("history") or [])
    history_section = ("最近对话：\n" + history_block) if history_block else ""
    sys_msg = SystemMessage(
        content=(
            "你是 Auto-BI 数据分析总控路由器。根据用户问题判断最合适路径：\n"
            "- sql_query: 针对预置巴西电商 Olist 9 表数仓的单问题统计/查询/排名/趋势。\n"
            "- deep_analysis: 复杂多维归因/对比/经营体检/“为什么下降”/“全面分析”，拆成 2-4 个正交子问题并行查库。\n"
            "- schema_query: 询问数仓有哪些表、字段或指标定义。\n"
            "- clarify: 仅当问题**极其模糊且无法合理假设**时（如单说“帮我查下”“看看数据”）才设为 clarify 并给 2-4 个选项。正常业务问题如“各州订单量”“月度销售额”“准时送达率”不要澄清！\n"
            "- chit_chat: 打招呼或与数据分析完全无关的闲聊。\n"
            f"{history_section}"
        )
    )
    human_msg = HumanMessage(content=f"用户问题：{effective_query}\n指定模式：{workspace_mode}")

    try:
        decision, tokens = await ainvoke_structured(RouteDecision, [sys_msg, human_msg], temperature=0.0)
    except Exception as exc:
        logger.warning(f"路由结构化解析失败，降级为 sql_query: {exc}")
        decision = RouteDecision(intent="sql_query", reasoning="路由降级至数仓查询")
        tokens = 0

    intent = decision.intent
    if (clarification_answer or already_clarified) and intent == "clarify":
        intent = "sql_query"
    if workspace_mode == "deep" and intent in {"sql_query", "clarify"}:
        intent = "deep_analysis"
        if not decision.sub_questions:
            decision.sub_questions = [
                f"{effective_query} — 核心总量与月度趋势",
                f"{effective_query} — 各州/区域分布对比",
                f"{effective_query} — 品类营收与评价满意度",
            ]
    if workspace_mode == "warehouse" and intent == "file_analysis":
        intent = "sql_query"
    if intent == "deep_analysis" and len(decision.sub_questions) < 2:
        decision.sub_questions = [
            f"{effective_query}（整体指标与时间趋势）",
            f"{effective_query}（地区与品类拆解）",
            f"{effective_query}（物流履约与评价评分）",
        ]

    return {
        "intent": intent,
        "routing_reasoning": decision.reasoning,
        "clarification_question": decision.clarification_question,
        "clarification_options": decision.clarification_options[:4],
        "sub_questions": decision.sub_questions[:4],
        "chart_preferences": decision.chart_preference or state.get("chart_preferences") or "auto",
        "total_tokens": tokens,
        "trace_events": [{
            "iteration": 1,
            "step": "router",
            "role": "规划师",
            "action": "plan",
            "thought": decision.reasoning or f"路由到 {intent}",
            "status": "ok",
            "duration_ms": int((time.perf_counter() - t0) * 1000),
            "tokens": tokens,
            "observation": {
                "intent": intent,
                "sub_questions": decision.sub_questions[:4] if intent == "deep_analysis" else [],
            },
        }],
    }


def route_after_router(state: AgentState) -> str:
    intent = state.get("intent") or "sql_query"
    if intent == "chit_chat":
        return "chit_chat_node"
    if intent == "clarify":
        return "clarify_node"
    if intent == "schema_query":
        return "schema_node"
    if intent == "file_analysis":
        return "file_agent_node"
    if intent == "deep_analysis":
        return "deep_planner_node"
    return "rag_schema_node"


# ─────────────────────────────────────────────
# 2. HITL Clarify / ChitChat / Schema
# ─────────────────────────────────────────────
def clarify_node(state: AgentState) -> Dict[str, Any]:
    """
    HITL 澄清节点（配合 compile(interrupt_before=['clarify_node'])）。
    相比 Python 3.11+ 限定的 async interrupt()，interrupt_before 在 Python 3.10-3.13 下均可稳定暂停与恢复。
    """
    reply_text = str(state.get("clarification_answer") or "").strip()
    orig_q = state.get("original_query") or state.get("query") or ""
    updated_q = f"{orig_q}（补充：{reply_text}）" if reply_text else orig_q
    return {
        "query": updated_q,
        "clarification_answer": None,
        "clarified": True,
        "trace_events": [{
            "iteration": 1, "step": "clarify", "role": "规划师", "action": "plan",
            "thought": f"收到用户澄清反馈：{reply_text or '无'}", "status": "ok",
            "duration_ms": 0, "tokens": 0,
        }],
    }


async def chit_chat_node(state: AgentState) -> Dict[str, Any]:
    return {
        "insights": (
            "你好！我是 **Auto-BI v3 智能数据分析工作台**。\n\n"
            "你可以直接问我：\n"
            "- **数仓查询**：`统计各州订单量和客单价 Top 10`\n"
            "- **深度归因**：`全面分析 Olist 订单增长与评价满意度下降原因`\n"
            "- **文件分析**：在左侧勾选或上传 CSV / Excel / Parquet / PDF 后提问"
        ),
        "executive_summary": "欢迎使用 Auto-BI v3。",
        "charts": [],
        "follow_up_questions": [
            "分析月度销售额 (GMV) 趋势",
            "各州准时送达率与平均评分对比",
            "营收最高的产品分类 Top 10",
        ],
    }


async def schema_node(state: AgentState) -> Dict[str, Any]:
    t0 = time.perf_counter()
    overview = semantic_layer.get_full_overview()
    profile = await asyncio.to_thread(duckdb_engine.get_warehouse_profile)
    row_map = {t["name"]: t["row_count"] for t in profile.get("tables", [])}

    lines = [
        f"### 数仓引擎：`{profile['engine'].upper()}` · {overview['description']}",
        "",
        "| 表 / 视图 | 行数 | 说明 |",
        "| --- | ---: | --- |",
    ]
    for tbl in overview["tables"]:
        cnt = row_map.get(tbl["name"])
        cnt_str = f"{cnt:,}" if isinstance(cnt, int) else "—"
        lines.append(f"| `{tbl['name']}` | {cnt_str} | {tbl['description']} |")

    lines.append("\n### 已认证业务指标")
    for m in overview["metrics"]:
        lines.append(f"- **{m['name']}**：{m['description']}")

    return {
        "insights": "\n".join(lines),
        "executive_summary": f"当前 {profile['engine'].upper()} 数仓已接入 {len(overview['tables'])} 张表/视图与 {len(overview['metrics'])} 个认证指标。",
        "charts": [],
        "engine_used": profile["engine"],
        "follow_up_questions": [
            "各州订单量与客户分布",
            "准时送达率与延迟订单占比",
            "支付方式分布与分期偏好",
        ],
        "trace_events": [{
            "iteration": 1, "step": "schema", "role": "语义层", "action": "profile",
            "thought": f"返回 {len(overview['tables'])} 张语义表与 {len(overview['metrics'])} 个认证指标",
            "status": "ok", "duration_ms": int((time.perf_counter() - t0) * 1000), "tokens": 0,
        }],
    }


# ─────────────────────────────────────────────
# 3. Hybrid RAG + Dynamic Schema Linking
# ─────────────────────────────────────────────
async def rag_schema_node(state: AgentState) -> Dict[str, Any]:
    t0 = time.perf_counter()
    query = state.get("query") or ""
    rag_res = await rag_service.hybrid_retrieve(query, top_k=3, kind_filter="business_metric")
    hits = rag_res["hits"]
    rag_context, rag_tables = rag_service.format_hits(hits)

    available = await asyncio.to_thread(duckdb_engine.list_tables)
    linked = semantic_layer.link_schema(query, available_tables=available, rag_tables=rag_tables, max_tables=5)
    golden = rag_service.search_golden_sql(query, dataset=semantic_layer.dataset_name, top_k=2)

    return {
        "linked_tables": linked["tables"],
        "schema_prompt": linked["prompt_text"],
        "rag_context": rag_context,
        "rag_hits": [{"name": h["name"], "score": h["score"], "source": h["source"]} for h in hits],
        "golden_examples": golden,
        "retry_count": 0,
        "sql_error": None,
        "guardrail_blocked": False,
        "trace_events": [{
            "iteration": 1,
            "step": "rag_schema",
            "role": "语义检索",
            "action": "search_metrics",
            "thought": (
                f"模式={rag_res['retrieval_mode']} (rerank={rag_res['reranked']})，"
                f"命中 {len(hits)} 条认证指标，剪枝保留表: {', '.join(linked['tables'])}"
            ),
            "status": "ok",
            "duration_ms": int((time.perf_counter() - t0) * 1000),
            "tokens": 0,
            "observation": {
                "hits": [h["name"] for h in hits],
                "tables": linked["tables"],
                "golden_fewshot": len(golden),
            },
        }],
    }


# ─────────────────────────────────────────────
# 4. Text2SQL Node (Structured Output)
# ─────────────────────────────────────────────
async def _generate_sql_once(
    query: str,
    schema_prompt: str,
    rag_context: str,
    golden_examples: List[Dict[str, Any]],
    history_text: str,
    engine_name: str,
    prev_sql: Optional[str] = None,
    prev_error: Optional[str] = None,
) -> tuple[SQLGenerationOutput, int]:
    dialect_guide = (
        "目标方言为 **DuckDB**（支持 STRFTIME(ts, '%Y-%m')、DATE_DIFF、EXTRACT(EPOCH FROM ...)、CTE、窗口函数；禁用 MySQL 特有 DATE_FORMAT）。"
        if engine_name == "duckdb"
        else "目标方言为 **SQLite**（使用 strftime('%Y-%m', col)、julianday() 差值）。"
    )
    golden_block = ""
    if golden_examples:
        golden_block = "### 历史已验证 Golden SQL（可参考风格）\n" + "\n\n".join(
            f"Q: {g['question']}\nSQL: {g['sql']}" for g in golden_examples
        )
    error_block = ""
    if prev_error:
        error_block = f"### ⚠️ 上一次 SQL 执行或护栏校验失败\nSQL:\n{prev_sql}\n原因:\n{prev_error}\n请分析并重写安全、正确的只读 SQL。"

    history_section = ("### 最近对话\n" + history_text) if history_text else ""
    sys_msg = SystemMessage(
        content=(
            "你是资深 BI 数据架构师，将业务问题转化为精确、安全的单条只读 SQL。\n"
            f"{dialect_guide}\n\n"
            f"{schema_prompt}\n\n"
            f"{rag_context}\n\n"
            f"{golden_block}\n\n"
            f"{history_section}\n\n"
            f"{error_block}\n\n"
            "要求：\n"
            "1. 仅允许单条 SELECT / WITH 只读查询。\n"
            "2. 涉及品类查询优先使用 `v_products_enriched.category_en`（英文名，勿用中文直接 WHERE）。\n"
            "3. 涉及取消订单注意拼写为 `'canceled'`（单 l）。\n"
            "4. 除数是 COUNT 时使用 `NULLIF(..., 0)` 避免除零。\n"
            "5. 明细汇总控制合理的 ORDER BY 与 LIMIT。"
        )
    )
    return await ainvoke_structured(SQLGenerationOutput, [sys_msg, HumanMessage(content=query)], temperature=0.0)


async def text2sql_node(state: AgentState) -> Dict[str, Any]:
    t0 = time.perf_counter()
    engine_name = duckdb_engine.engine_name
    history_text = _format_history(state.get("history") or [])
    out, tokens = await _generate_sql_once(
        query=state.get("query") or "",
        schema_prompt=state.get("schema_prompt") or "",
        rag_context=state.get("rag_context") or "",
        golden_examples=state.get("golden_examples") or [],
        history_text=history_text,
        engine_name=engine_name,
        prev_sql=state.get("sql_query"),
        prev_error=state.get("sql_error"),
    )
    attempt = int(state.get("retry_count") or 0) + 1
    return {
        "sql_query": out.sql,
        "sql_explanation": out.explanation,
        "used_metrics": out.used_metrics,
        "total_tokens": tokens,
        "trace_events": [{
            "iteration": attempt,
            "step": "text2sql",
            "role": "SQL 架构师",
            "action": "generate_sql",
            "thought": out.explanation or "生成只读分析 SQL",
            "status": "ok",
            "duration_ms": int((time.perf_counter() - t0) * 1000),
            "tokens": tokens,
            "observation": {"sql": out.sql, "tables": out.tables, "metrics": out.used_metrics},
        }],
    }


# ─────────────────────────────────────────────
# 5. SQLGlot Guardrail + Executor Node
# ─────────────────────────────────────────────
async def guardrail_execute_node(state: AgentState) -> Dict[str, Any]:
    t0 = time.perf_counter()
    raw_sql = state.get("sql_query") or ""
    engine_name = duckdb_engine.engine_name
    available = await asyncio.to_thread(duckdb_engine.list_tables)
    attempt = int(state.get("retry_count") or 0) + 1

    guard = validate_and_rewrite_sql(
        raw_sql,
        read_dialect=engine_name,
        target_dialect=engine_name,
        allowed_tables=available if available else None,
        max_rows=settings.SQL_MAX_ROWS,
    )
    if not guard.ok:
        err_msg = "；".join(guard.errors)
        return {
            "sql_error": err_msg,
            "guardrail_blocked": True,
            "guardrail_warnings": guard.warnings,
            "retry_count": attempt,
            "engine_used": engine_name,
            "trace_events": [{
                "iteration": attempt,
                "step": "sql_guardrail",
                "role": "安全护栏",
                "action": "review_sql",
                "thought": f"SQLGlot AST 拦截：{err_msg}",
                "status": "blocked",
                "duration_ms": int((time.perf_counter() - t0) * 1000),
                "tokens": 0,
                "observation": {"errors": guard.errors},
            }],
        }

    exec_res = await asyncio.to_thread(duckdb_engine.execute_query, guard.sql)
    if not exec_res["ok"]:
        return {
            "sql_query": guard.sql,
            "sql_error": exec_res["error"],
            "guardrail_blocked": False,
            "guardrail_warnings": guard.warnings,
            "retry_count": attempt,
            "engine_used": exec_res["engine"],
            "trace_events": [{
                "iteration": attempt,
                "step": "sql_executor",
                "role": "执行引擎",
                "action": "execute_sql",
                "thought": f"执行失败：{str(exec_res['error'])[:180]}",
                "status": "error",
                "duration_ms": exec_res["duration_ms"],
                "tokens": 0,
                "observation": {"error": exec_res["error"], "sql": guard.sql},
            }],
        }

    # Result Sanity Verifier：首次返回 0 行或全 NULL 聚合时自动触发 1 次反思自纠
    sanity_retried = bool(state.get("sanity_retried"))
    rows = exec_res["rows"]
    cols = exec_res["columns"]
    all_null_agg = (
        len(rows) == 1
        and len(cols) >= 1
        and all(v is None for v in rows[0].values())
    )
    if (len(rows) == 0 or all_null_agg) and not sanity_retried and attempt < MAX_SQL_ATTEMPTS:
        reason = "查询返回 0 行" if len(rows) == 0 else "查询仅返回全 NULL 聚合行"
        hint = (
            f"{reason}。请自检 WHERE 筛选值拼写/大小写（例如 'canceled' 为单 l、品类请使用英文 v_products_enriched.category_en）"
            "或日期范围是否超出数据覆盖区间，适当修正后重写只读 SQL。"
        )
        return {
            "sql_query": guard.sql,
            "sql_error": hint,
            "sql_columns": cols,
            "sql_result": rows,
            "sql_row_count": len(rows),
            "guardrail_blocked": False,
            "guardrail_warnings": guard.warnings,
            "retry_count": attempt,
            "sanity_retried": True,
            "engine_used": exec_res["engine"],
            "trace_events": [{
                "iteration": attempt,
                "step": "result_verifier",
                "role": "结果自检",
                "action": "review_sql",
                "thought": f"触发 Sanity 自纠：{reason}",
                "status": "blocked",
                "duration_ms": int((time.perf_counter() - t0) * 1000),
                "tokens": 0,
                "observation": {"reason": reason, "sql": guard.sql},
            }],
        }

    return {
        "sql_query": guard.sql,
        "sql_columns": exec_res["columns"],
        "sql_result": exec_res["rows"],
        "sql_row_count": exec_res["row_count"],
        "sql_error": None,
        "guardrail_blocked": False,
        "guardrail_warnings": guard.warnings,
        "engine_used": exec_res["engine"],
        "trace_events": [{
            "iteration": attempt,
            "step": "sql_executor",
            "role": "执行引擎",
            "action": "execute_sql",
            "thought": (
                f"SQLGlot 校验通过，{exec_res['engine'].upper()} 返回 {exec_res['row_count']} 行 "
                f"({exec_res['duration_ms']}ms)"
            ),
            "status": "ok",
            "duration_ms": int((time.perf_counter() - t0) * 1000),
            "tokens": 0,
            "observation": {
                "tables_used": guard.tables_used,
                "row_count": exec_res["row_count"],
                "warnings": guard.warnings,
                "engine": exec_res["engine"],
            },
        }],
    }


def route_after_guardrail_execute(state: AgentState) -> str:
    if state.get("sql_error"):
        if int(state.get("retry_count") or 0) < MAX_SQL_ATTEMPTS:
            return "text2sql_node"
        return "synthesizer_node"
    return "synthesizer_node"


# ─────────────────────────────────────────────
# 6. Deep Analysis Parallel Fan-out (Send API)
# ─────────────────────────────────────────────
async def deep_planner_node(state: AgentState) -> Dict[str, Any]:
    subs = state.get("sub_questions") or [state.get("query") or ""]
    return {
        "trace_events": [{
            "iteration": 1, "step": "deep_planner", "role": "规划师", "action": "plan",
            "thought": f"拆解为 {len(subs)} 个子问题，启动 LangGraph Send 并行扇出",
            "status": "ok", "duration_ms": 0, "tokens": 0,
            "observation": {"sub_questions": subs},
        }],
    }


def fan_out_subtasks(state: AgentState) -> List[Send]:
    subs = (state.get("sub_questions") or [])[:4]
    if not subs:
        subs = [state.get("query") or ""]
    return [Send("sql_worker_node", {"question": q}) for q in subs]


async def sql_worker_node(payload: Dict[str, Any]) -> Dict[str, Any]:
    t0 = time.perf_counter()
    q = payload.get("question") or ""
    engine_name = duckdb_engine.engine_name
    available = await asyncio.to_thread(duckdb_engine.list_tables)

    rag_res = await rag_service.hybrid_retrieve(q, top_k=2, kind_filter="business_metric")
    rag_context, rag_tables = rag_service.format_hits(rag_res["hits"])
    linked = semantic_layer.link_schema(q, available_tables=available, rag_tables=rag_tables, max_tables=5)
    golden = rag_service.search_golden_sql(q, dataset=semantic_layer.dataset_name, top_k=1)

    tokens = 0
    last_sql = ""
    last_err: Optional[str] = None
    for _ in range(2):
        out, tok = await _generate_sql_once(
            query=q,
            schema_prompt=linked["prompt_text"],
            rag_context=rag_context,
            golden_examples=golden,
            history_text="",
            engine_name=engine_name,
            prev_sql=last_sql or None,
            prev_error=last_err,
        )
        tokens += tok
        last_sql = out.sql
        guard = validate_and_rewrite_sql(
            last_sql, read_dialect=engine_name, target_dialect=engine_name,
            allowed_tables=available if available else None, max_rows=100,
        )
        if not guard.ok:
            last_err = "；".join(guard.errors)
            continue
        last_sql = guard.sql
        res = await asyncio.to_thread(duckdb_engine.execute_query, guard.sql, max_rows=100)
        if res["ok"]:
            sr: SubTaskResult = {
                "question": q, "sql_query": guard.sql, "columns": res["columns"],
                "rows": res["rows"][:25], "row_count": res["row_count"],
                "duration_ms": res["duration_ms"], "ok": True, "error": None,
            }
            return {
                "sub_results": [sr],
                "total_tokens": tokens,
                "trace_events": [{
                    "iteration": 1, "step": "sql_worker", "role": "并行子分析员", "action": "execute_sql",
                    "thought": f"子任务完成：{q[:40]} → {res['row_count']} 行",
                    "status": "ok", "duration_ms": int((time.perf_counter() - t0) * 1000),
                    "tokens": tokens, "observation": {"question": q, "rows": res["row_count"]},
                }],
            }
        last_err = res["error"]

    sr_fail: SubTaskResult = {
        "question": q, "sql_query": last_sql, "columns": [], "rows": [],
        "row_count": 0, "duration_ms": int((time.perf_counter() - t0) * 1000),
        "ok": False, "error": last_err,
    }
    return {
        "sub_results": [sr_fail],
        "total_tokens": tokens,
        "trace_events": [{
            "iteration": 1, "step": "sql_worker", "role": "并行子分析员", "action": "execute_sql",
            "thought": f"子任务失败：{q[:40]} ({last_err})",
            "status": "error", "duration_ms": int((time.perf_counter() - t0) * 1000), "tokens": tokens,
        }],
    }


# ─────────────────────────────────────────────
# 7. File / Python Sandbox Subgraph (Native Tool Calling)
# ─────────────────────────────────────────────
async def file_agent_node(state: AgentState) -> Dict[str, Any]:
    t0 = time.perf_counter()
    query = state.get("query") or ""
    upload_dir = state.get("upload_dir") or ""
    selected_files = state.get("selected_files") or []
    user_id = int(state.get("user_id") or 0)
    task_mode = state.get("task_mode") or "analysis"
    allow_web_search = bool(state.get("allow_web_search", False))
    output_type = state.get("output_type") or "auto"

    # 把选中文件注册为隔离内存 DuckDB 并自动做字段画像
    session_con, meta = await asyncio.to_thread(
        duckdb_engine.build_session_connection, upload_dir, selected_files
    )
    tables_profile = meta["tables"]
    table_names = meta["table_names"]
    reg_errors = meta.get("errors") or []
    pdf_files = [f for f in selected_files if f.lower().endswith(".pdf")]

    # 检索通用分析剧本 RAG
    pb_res = await rag_service.hybrid_retrieve(query, top_k=2, kind_filter="analysis_playbook")
    playbook_text, _ = rag_service.format_hits(pb_res["hits"])

    # 运行上下文可变收集器
    collected: Dict[str, Any] = {
        "code": "",
        "stdout": "",
        "stderr": "",
        "plots": [],
        "generated_files": [],
        "sandbox_mode": None,
        "sql_query": None,
        "sql_columns": [],
        "sql_rows": [],
        "traces": [],
        "tokens": 0,
    }

    # 构建 Native LangChain Tools（无正则解析！）
    @tool
    def profile_dataset() -> str:
        """查看当前会话已注册的 DuckDB 数据表、行列数、字段类型、空值率与样本行。"""
        return json.dumps(tables_profile, ensure_ascii=False, default=str)[:4000]

    @tool
    def query_uploaded_duckdb(sql: str) -> str:
        """对已上传的结构化文件（CSV/Excel/Parquet/JSON/SQLite）执行只读 DuckDB SQL 聚合查询。"""
        guard = validate_and_rewrite_sql(
            sql, read_dialect="duckdb", target_dialect="duckdb",
            allowed_tables=table_names, max_rows=settings.SQL_MAX_ROWS,
        )
        if not guard.ok:
            return json.dumps({"ok": False, "errors": guard.errors}, ensure_ascii=False)
        res = duckdb_engine.execute_on_connection(session_con, guard.sql, max_rows=settings.SQL_MAX_ROWS)
        if res["ok"]:
            collected["sql_query"] = guard.sql
            collected["sql_columns"] = res["columns"]
            collected["sql_rows"] = res["rows"]
        preview = {**res, "rows": res["rows"][:30]}
        return json.dumps(preview, ensure_ascii=False, default=str)[:4000]

    @tool
    def run_python_analysis(code: str) -> str:
        """在受限 Python 沙箱中执行分析/清洗/绘图代码。可用 UPLOAD_DIR/GENERATED_DIR/load_data(filename)/load_pdf(filename)/plt。图表请 plt.savefig 保存至 GENERATED_DIR。"""
        collected["code"] = code
        res = sandbox_execute(code, user_id=user_id)
        collected["sandbox_mode"] = res.get("sandbox_mode")
        collected["stdout"] = res.get("stdout", "")
        collected["stderr"] = res.get("stderr", "")
        if res.get("plots"):
            collected["plots"] = list(dict.fromkeys(collected["plots"] + res["plots"]))[:3]
        if res.get("generated_files"):
            collected["generated_files"] = list(dict.fromkeys(collected["generated_files"] + res["generated_files"]))
        summary = {
            "success": res["success"],
            "sandbox_mode": res.get("sandbox_mode"),
            "stdout": res.get("stdout", "")[:2000],
            "stderr": res.get("stderr", "")[:1000],
            "plots_count": len(res.get("plots") or []),
            "generated_files": res.get("generated_files") or [],
        }
        return json.dumps(summary, ensure_ascii=False)

    @tool
    def read_pdf_document(filename: str, max_pages: int = 10) -> str:
        """读取上传的 PDF 文件文本内容与页数信息（仅适用于 .pdf 文件）。"""
        try:
            import pymupdf as fitz
        except ImportError:
            try:
                import fitz
            except ImportError:
                return json.dumps({"ok": False, "error": "当前环境未安装 PyMuPDF"}, ensure_ascii=False)
        base = os.path.abspath(upload_dir)
        path = os.path.abspath(os.path.normpath(os.path.join(base, filename)))
        if os.path.commonpath([base, path]) != base or not os.path.isfile(path):
            return json.dumps({"ok": False, "error": "PDF 文件不存在"}, ensure_ascii=False)
        try:
            doc = fitz.open(path)
        except Exception as exc:
            return json.dumps({"ok": False, "error": f"PDF 无法打开或已损坏: {exc}"}, ensure_ascii=False)
        try:
            texts = []
            for i in range(min(int(max_pages), doc.page_count, 20)):
                t = (doc.load_page(i).get_text("text", sort=True) or "").strip()
                if t:
                    texts.append(f"[Page {i+1}]\n{t}")
            return json.dumps({"ok": True, "page_count": doc.page_count, "text": "\n\n".join(texts)[:5000]}, ensure_ascii=False)
        finally:
            doc.close()

    tools = [profile_dataset, query_uploaded_duckdb, run_python_analysis]
    if pdf_files:
        tools.append(read_pdf_document)

    if allow_web_search:
        @tool
        def web_search_info(search_query: str) -> str:
            """仅当用户明确开启联网检索时调用，搜索最新外部公开信息。"""
            from services.web_search import web_search
            return web_search(search_query, max_results=4) or "无搜索结果"

        tools.append(web_search_info)

    tool_map = {t.name: t for t in tools}

    profile_brief = json.dumps(tables_profile, ensure_ascii=False, default=str)[:3500]
    reg_err_note = (
        f"\n- ⚠️ 部分文件未注册成功（请如实告知用户）: {json.dumps(reg_errors, ensure_ascii=False)}"
        if reg_errors
        else ""
    )
    sys_msg = SystemMessage(
        content=(
            "你是 Auto-BI 高级数据科学 Agent，通过调用工具完成用户对上传文件的分析或清洗任务。\n"
            f"- 当前模式: {task_mode}（analysis=只读洞察，transform=清洗派生并导出 CSV 到 GENERATED_DIR）\n"
            f"- 输出偏好: {output_type}\n"
            f"- 已注册 DuckDB 内存表（可直接用 query_uploaded_duckdb 高速聚合）: {table_names}\n"
            f"- 已上传 PDF: {pdf_files}{reg_err_note}\n\n"
            f"### 文件画像摘要\n{profile_brief}\n\n"
            f"{playbook_text}\n\n"
            "工作策略：\n"
            "1. 优先用 `query_uploaded_duckdb` 高速完成聚合计算；\n"
            "2. 若需要画图、预测、异常检测、相关性热力图、清洗并导出 CSV/Excel，调用 `run_python_analysis`（生成 1-2 张高质量图或结果 CSV 到 GENERATED_DIR，使用 `load_data('文件名')` 读取，勿 print 大表，勿用 os.system/subprocess/网络）；\n"
            "3. 工具报错时阅读错误信息并修正后重试；\n"
            "4. 拿到真实结果后，直接输出结构清晰的中文 Markdown 最终分析报告（不要输出 Python 代码块，不要虚构未计算出的数字）。"
        )
    )
    messages = [sys_msg, HumanMessage(content=f"用户需求：{query}\n选中文件：{selected_files}")]

    llm = get_llm()
    llm_with_tools = llm.bind_tools(tools)
    final_markdown = ""
    used_native_tools = False

    try:
        for turn in range(1, MAX_FILE_TOOL_TURNS + 1):
            step_t0 = time.perf_counter()
            ai_msg = await llm_with_tools.ainvoke(messages)
            collected["tokens"] += _extract_tokens(ai_msg)
            messages.append(ai_msg)

            tool_calls = getattr(ai_msg, "tool_calls", None) or []
            if not tool_calls:
                raw_content = ai_msg.content if hasattr(ai_msg, "content") else str(ai_msg)
                # 兜底：若模型不支持 native tool_calls 而直接吐了 python 代码块
                code_fallback = _extract_python_code(raw_content)
                if not used_native_tools and code_fallback and turn == 1:
                    res = await asyncio.to_thread(sandbox_execute, code_fallback, user_id)
                    collected["code"] = code_fallback
                    collected["sandbox_mode"] = res.get("sandbox_mode")
                    collected["stdout"] = res.get("stdout", "")
                    collected["stderr"] = res.get("stderr", "")
                    collected["plots"] = res.get("plots") or []
                    collected["generated_files"] = res.get("generated_files") or []
                    collected["traces"].append({
                        "iteration": turn, "step": "run_python_analysis", "role": "沙箱执行",
                        "action": "execute_code", "thought": "模型内联代码，自动送入安全沙箱执行",
                        "status": "ok" if res["success"] else "error",
                        "duration_ms": int((time.perf_counter() - step_t0) * 1000),
                        "tokens": _extract_tokens(ai_msg),
                        "observation": {"sandbox_mode": res.get("sandbox_mode"), "plots": len(collected["plots"])},
                    })
                    messages.append(HumanMessage(content=f"沙箱执行结果：\nstdout:\n{res.get('stdout','')[:2000]}\nstderr:\n{res.get('stderr','')[:800]}\n请基于结果输出最终中文 Markdown 报告（不要代码）。"))
                    continue
                final_markdown = re.sub(r"<think>.*?</think>", "", raw_content, flags=re.DOTALL).strip()
                final_markdown = re.sub(r"```(?:python|py)?\s*\n.*?```", "", final_markdown, flags=re.DOTALL | re.IGNORECASE).strip()
                collected["traces"].append({
                    "iteration": turn, "step": "file_synthesizer", "role": "报告撰写员",
                    "action": "finish", "thought": "汇总工具结果并输出分析报告",
                    "status": "ok", "duration_ms": int((time.perf_counter() - step_t0) * 1000),
                    "tokens": _extract_tokens(ai_msg),
                })
                break

            used_native_tools = True
            for tc in tool_calls:
                tc_name = tc.get("name", "")
                tc_args = tc.get("args") or {}
                tc_id = tc.get("id") or f"call_{turn}_{tc_name}"
                fn = tool_map.get(tc_name)
                call_t0 = time.perf_counter()
                if fn is None:
                    obs = f"未知工具: {tc_name}"
                    status = "error"
                else:
                    try:
                        obs = await asyncio.to_thread(fn.invoke, tc_args)
                        status = "ok"
                        try:
                            obs_obj = json.loads(obs) if isinstance(obs, str) else {}
                            if obs_obj.get("ok") is False or obs_obj.get("success") is False:
                                status = "error"
                        except Exception:
                            pass
                    except Exception as exc:
                        obs = json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False)
                        status = "error"

                messages.append(ToolMessage(content=str(obs), tool_call_id=tc_id))
                role_label = {
                    "profile_dataset": "画像引擎",
                    "query_uploaded_duckdb": "DuckDB 查询",
                    "run_python_analysis": "Python 沙箱",
                    "read_pdf_document": "PDF 解析",
                    "web_search_info": "联网检索",
                }.get(tc_name, tc_name)
                collected["traces"].append({
                    "iteration": turn, "step": tc_name, "role": role_label,
                    "action": tc_name,
                    "thought": f"调用工具 {tc_name}",
                    "status": status,
                    "duration_ms": int((time.perf_counter() - call_t0) * 1000),
                    "tokens": 0,
                    "observation": {"preview": str(obs)[:300]},
                })
    except Exception as exc:
        logger.error(f"File agent failed: {exc}", exc_info=True)
        final_markdown = f"文件分析执行失败：{exc}"
        collected["traces"].append({
            "iteration": 1, "step": "file_agent", "role": "文件分析员", "action": "error",
            "thought": str(exc), "status": "error",
            "duration_ms": int((time.perf_counter() - t0) * 1000), "tokens": 0,
        })
    finally:
        session_con.close()

    return {
        "insights": final_markdown or collected["stdout"][:2000] or "分析完成。",
        "executive_summary": (final_markdown.splitlines()[0][:120] if final_markdown else "文件分析完成。"),
        "executed_code": collected["code"],
        "stdout": collected["stdout"],
        "stderr": collected["stderr"],
        "plots": collected["plots"],
        "generated_files": collected["generated_files"],
        "sandbox_mode": collected["sandbox_mode"],
        "sql_query": collected["sql_query"],
        "sql_columns": collected["sql_columns"],
        "sql_result": collected["sql_rows"],
        "sql_row_count": len(collected["sql_rows"]),
        "file_profile": tables_profile,
        "engine_used": "duckdb_session" if table_names else "python_sandbox",
        "total_tokens": collected["tokens"],
        "trace_events": collected["traces"],
        "follow_up_questions": [
            "检查缺失值、重复行和异常值分布",
            "生成一份可下载的汇总结果表 CSV",
            "进一步做相关性或趋势变化分析",
        ],
    }


# ─────────────────────────────────────────────
# 8. Synthesizer Node (Unified Report + Validated ECharts)
# ─────────────────────────────────────────────
async def synthesizer_node(state: AgentState) -> Dict[str, Any]:
    t0 = time.perf_counter()
    query = state.get("query") or ""
    sub_results = state.get("sub_results") or []
    sql_result = state.get("sql_result") or []
    sql_columns = state.get("sql_columns") or (list(sql_result[0].keys()) if sql_result else [])
    sql_error = state.get("sql_error")
    pref = state.get("chart_preferences") or "auto"
    skip_report_llm = bool(state.get("skip_report_llm"))

    # 若 SQL 彻底失败（重试耗尽或被护栏拦截），如实报错，绝不伪造成功！
    if sql_error and not sql_result and not sub_results:
        return {
            "insights": f"未能完成安全查询：{sql_error}\n\n请尝试换一种表述或缩小查询范围。",
            "executive_summary": f"查询未执行成功：{sql_error[:100]}",
            "charts": [],
            "follow_up_questions": [
                "查看当前数仓有哪些表和指标",
                "统计各州订单量 Top 10",
                "分析月度销售额趋势",
            ],
            "trace_events": [{
                "iteration": 1, "step": "synthesizer", "role": "报告撰写员", "action": "finish",
                "thought": "SQL 未通过执行或安全护栏，如实返回失败原因。", "status": "error",
                "duration_ms": int((time.perf_counter() - t0) * 1000), "tokens": 0,
            }],
        }

    # 汇总数据给 LLM
    if sub_results:
        data_blob = json.dumps(
            [
                {
                    "sub_question": r.get("question"),
                    "ok": r.get("ok"),
                    "row_count": r.get("row_count"),
                    "sample_rows": (r.get("rows") or [])[:15],
                    "error": r.get("error"),
                }
                for r in sub_results
            ],
            ensure_ascii=False,
            default=str,
        )[:9000]
        mode_note = "本次为【深度并行归因】模式，请综合多个子查询结果形成统一结论并输出简洁 Markdown 报告。"
        first_ok = next((r for r in sub_results if r.get("ok") and r.get("rows")), None)
        det_charts = (
            _auto_build_chart_from_rows(first_ok["rows"], first_ok.get("columns") or [], pref=pref, title=str(first_ok.get("question") or "")[:36])
            if first_ok
            else []
        )
    else:
        if not sql_result:
            return {
                "insights": "查询已成功执行，但未匹配到符合条件的数据记录。",
                "executive_summary": "查询结果为空。",
                "charts": [],
                "follow_up_questions": ["放宽筛选条件重试", "查看订单状态与品类分布"],
            }
        data_blob = json.dumps(sql_result[:40], ensure_ascii=False, default=str)[:8000]
        mode_note = f"本次为单查询模式，共返回 {len(sql_result)} 行（以下展示前 40 行）。图表偏好: {pref}。"
        det_charts = _auto_build_chart_from_rows(sql_result, sql_columns, pref=pref, title=query[:36])

    # SSE 真流式路径：确定性绑定图表（0ms、零数值幻觉）+ 将 prompt 交给 SSE 层逐 token 流式吐出
    if skip_report_llm and not isinstance(get_llm(), MockLLM):
        stream_sys = (
            "你是资深商业智能分析师。请严格基于下方真实查询结果输出简洁清晰的中文 Markdown 报告：\n"
            f"{mode_note}\n"
            "结构要求：\n"
            "1. **核心结论**（1-2 句直击关键数字，严禁编造数据）；\n"
            "2. **关键发现**（3-5 条要点）；\n"
            "3. **业务建议**（2-3 条可执行动作）。\n"
            "注意：不要输出 SQL 或 Python 代码块，不要重复输出大段原始 JSON。"
        )
        stream_usr = f"用户问题：{query}\n\n真实查询数据：\n{data_blob}"
        return {
            "charts": det_charts,
            "insights": f"已返回 {len(sql_result) or len(sub_results)} 条结果。",
            "executive_summary": "正在流式生成分析报告...",
            "stream_prompt_system": stream_sys,
            "stream_prompt_user": stream_usr,
            "follow_up_questions": [
                "按时间维度看月度变化趋势",
                "对比 Top 5 与尾部区域的差距",
                "深入分析影响指标的关键因素",
            ],
            "trace_events": [{
                "iteration": 1, "step": "synthesizer", "role": "确定性图表", "action": "analyze",
                "thought": f"已完成确定性图表绑定 ({len(det_charts)} 张)，移交 SSE 逐 token 流式撰写报告",
                "status": "ok", "duration_ms": int((time.perf_counter() - t0) * 1000),
                "tokens": 0, "observation": {"charts_count": len(det_charts), "streaming": True},
            }],
        }

    sys_msg = SystemMessage(
        content=(
            "你是资深商业智能分析师与 ECharts 可视化专家。\n"
            f"{mode_note}\n"
            "请严格基于真实数据生成 InsightReport JSON：\n"
            "- `executive_summary`: 1-2 句直击结论，含关键数字；\n"
            "- `key_findings`: 3-5 条有数据支撑的发现；\n"
            "- `recommendations`: 2-3 条具体可执行建议；\n"
            "- `follow_up_questions`: 3 个适合继续追问的简短问题；\n"
            "- `markdown_report`: 简洁清晰的中文 Markdown 报告（先结论后依据，不含 Python 代码）；\n"
            "- `chart_specs`: 优先输出 0-2 个列映射规范 `{type, title, x_col, y_cols, series_names, max_items}`，由后端直接填写真实数据以防数值幻觉。"
        )
    )
    human_msg = HumanMessage(content=f"用户问题：{query}\n\n真实查询数据：\n{data_blob}")

    try:
        report, tokens = await ainvoke_structured(InsightReport, [sys_msg, human_msg], temperature=0.1)
        bound_charts: List[Dict[str, Any]] = []
        if report.chart_specs and sql_result:
            for cs in report.chart_specs[:2]:
                b = _bind_chart_spec(cs, sql_result, sql_columns)
                if b:
                    bound_charts.append(b)
        if not bound_charts:
            bound_charts = det_charts
        return {
            "charts": bound_charts,
            "insights": report.markdown_report,
            "executive_summary": report.executive_summary,
            "follow_up_questions": report.follow_up_questions[:3],
            "total_tokens": tokens,
            "trace_events": [{
                "iteration": 1, "step": "synthesizer", "role": "洞察分析师", "action": "analyze",
                "thought": report.executive_summary[:160],
                "status": "ok", "duration_ms": int((time.perf_counter() - t0) * 1000),
                "tokens": tokens, "observation": {"charts_count": len(bound_charts), "deterministic": True},
            }],
        }
    except Exception as exc:
        logger.warning(f"Synthesizer 结构化生成失败，返回数据摘要兜底: {exc}")
        return {
            "charts": det_charts,
            "insights": f"查询成功返回 {len(sql_result)} 行数据，可在下方数据表查看明细。（报告生成异常: {exc}）",
            "executive_summary": f"已返回 {len(sql_result)} 行查询结果。",
            "follow_up_questions": [],
            "trace_events": [{
                "iteration": 1, "step": "synthesizer", "role": "洞察分析师", "action": "analyze",
                "thought": f"报告降级: {exc}", "status": "error",
                "duration_ms": int((time.perf_counter() - t0) * 1000), "tokens": 0,
            }],
        }


# ─────────────────────────────────────────────
# 9. Graph Builder + Checkpointer Lifecycle
# ─────────────────────────────────────────────
def build_workflow() -> StateGraph:
    wf = StateGraph(AgentState)
    wf.add_node("router_node", router_node)
    wf.add_node("clarify_node", clarify_node)
    wf.add_node("chit_chat_node", chit_chat_node)
    wf.add_node("schema_node", schema_node)
    wf.add_node("rag_schema_node", rag_schema_node)
    wf.add_node("text2sql_node", text2sql_node)
    wf.add_node("guardrail_execute_node", guardrail_execute_node)
    wf.add_node("deep_planner_node", deep_planner_node)
    wf.add_node("sql_worker_node", sql_worker_node)
    wf.add_node("file_agent_node", file_agent_node)
    wf.add_node("synthesizer_node", synthesizer_node)

    wf.set_entry_point("router_node")
    wf.add_conditional_edges(
        "router_node",
        route_after_router,
        {
            "chit_chat_node": "chit_chat_node",
            "clarify_node": "clarify_node",
            "schema_node": "schema_node",
            "file_agent_node": "file_agent_node",
            "deep_planner_node": "deep_planner_node",
            "rag_schema_node": "rag_schema_node",
        },
    )

    wf.add_edge("clarify_node", "router_node")
    wf.add_edge("chit_chat_node", END)
    wf.add_edge("schema_node", END)
    wf.add_edge("file_agent_node", END)

    wf.add_edge("rag_schema_node", "text2sql_node")
    wf.add_edge("text2sql_node", "guardrail_execute_node")
    wf.add_conditional_edges(
        "guardrail_execute_node",
        route_after_guardrail_execute,
        {"text2sql_node": "text2sql_node", "synthesizer_node": "synthesizer_node"},
    )

    wf.add_conditional_edges("deep_planner_node", fan_out_subtasks, ["sql_worker_node"])
    wf.add_edge("sql_worker_node", "synthesizer_node")
    wf.add_edge("synthesizer_node", END)

    return wf


_compiled_graph = None
_checkpointer_cm = None
_init_lock = asyncio.Lock()


async def get_unified_graph():
    """获取带 AsyncSqliteSaver 持久化 Checkpointer 的单例编译图"""
    global _compiled_graph, _checkpointer_cm
    if _compiled_graph is not None:
        return _compiled_graph
    async with _init_lock:
        if _compiled_graph is not None:
            return _compiled_graph
        wf = build_workflow()
        try:
            from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver

            os.makedirs(os.path.dirname(settings.checkpoint_db_file), exist_ok=True)
            _checkpointer_cm = AsyncSqliteSaver.from_conn_string(settings.checkpoint_db_file)
            saver = await _checkpointer_cm.__aenter__()
            _compiled_graph = wf.compile(checkpointer=saver, interrupt_before=["clarify_node"])
            logger.info(f"✅ LangGraph 1.0+ 已启用 AsyncSqliteSaver + HITL: {settings.checkpoint_db_file}")
        except Exception as exc:
            from langgraph.checkpoint.memory import MemorySaver

            logger.warning(f"⚠️ AsyncSqliteSaver 初始化失败，回退 MemorySaver: {exc}")
            _compiled_graph = wf.compile(checkpointer=MemorySaver(), interrupt_before=["clarify_node"])
        return _compiled_graph


async def close_unified_graph() -> None:
    global _compiled_graph, _checkpointer_cm
    if _checkpointer_cm is not None:
        try:
            await _checkpointer_cm.__aexit__(None, None, None)
        except Exception:
            pass
    _checkpointer_cm = None
    _compiled_graph = None
