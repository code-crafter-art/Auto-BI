"""
Auto-BI v3 统一 LangGraph 状态定义

关键改进：
- 使用可重置 reducer（_resettable_list / _resettable_int），
  在保留 Send 并行扇出安全聚合的同时，允许每轮新提问通过 {"__reset__": ...}
  清空上一轮残留的 sub_results / trace_events / total_tokens，彻底杜绝跨轮状态污染。
"""
from __future__ import annotations

from typing import Annotated, Any, Dict, List, Optional, TypedDict


def _resettable_list(left: Any, right: Any) -> List[Any]:
    if right is None:
        return []
    if isinstance(right, dict) and "__reset__" in right:
        val = right["__reset__"]
        return list(val) if isinstance(val, list) else []
    left_list = left if isinstance(left, list) else []
    right_list = right if isinstance(right, list) else [right]
    return left_list + right_list


def _resettable_int(left: Any, right: Any) -> int:
    if right is None:
        return 0
    if isinstance(right, dict) and "__reset__" in right:
        return int(right["__reset__"] or 0)
    return int(left or 0) + int(right or 0)


class SubTaskResult(TypedDict, total=False):
    question: str
    sql_query: str
    columns: List[str]
    rows: List[Dict[str, Any]]
    row_count: int
    duration_ms: int
    ok: bool
    error: Optional[str]


class TraceEvent(TypedDict, total=False):
    iteration: int
    step: str
    role: str
    thought: str
    action: str
    status: str  # ok | error | blocked | info
    duration_ms: int
    tokens: int
    observation: Dict[str, Any]


class AgentState(TypedDict, total=False):
    # 输入与会话元信息
    query: str
    original_query: str
    clarification_answer: Optional[str]
    clarified: bool
    workspace_mode: str  # auto | warehouse | file | deep
    task_mode: str       # analysis | transform
    output_type: str     # auto | report | chart | table | file
    allow_web_search: bool
    skip_report_llm: bool
    chart_preferences: str
    history: List[Dict[str, Any]]
    user_id: Optional[int]
    session_id: Optional[str]
    selected_files: List[str]
    upload_dir: Optional[str]
    generated_dir: Optional[str]

    # 路由决策
    intent: Optional[str]
    routing_reasoning: Optional[str]
    clarification_question: Optional[str]
    clarification_options: List[str]
    sub_questions: List[str]

    # 语义层 & RAG
    linked_tables: List[str]
    schema_prompt: str
    rag_context: str
    rag_hits: List[Dict[str, Any]]
    golden_examples: List[Dict[str, Any]]

    # SQL 子图
    sql_query: Optional[str]
    sql_explanation: Optional[str]
    sql_columns: List[str]
    sql_result: List[Dict[str, Any]]
    sql_row_count: int
    sql_error: Optional[str]
    guardrail_warnings: List[str]
    guardrail_blocked: bool
    retry_count: int
    sanity_retried: bool
    engine_used: Optional[str]

    # 并行扇出归因结果（同一轮内安全聚合，跨轮可重置）
    sub_results: Annotated[List[SubTaskResult], _resettable_list]

    # 文件/Python 沙箱子图
    executed_code: Optional[str]
    stdout: str
    stderr: str
    plots: List[str]
    generated_files: List[str]
    sandbox_mode: Optional[str]
    file_profile: List[Dict[str, Any]]

    # 真流式报告上下文（当 skip_report_llm=True 时由 SSE 层逐 token 生成报告）
    stream_prompt_system: Optional[str]
    stream_prompt_user: Optional[str]

    # 最终输出
    charts: List[Dict[str, Any]]
    insights: str
    executive_summary: str
    follow_up_questions: List[str]
    used_metrics: List[str]
    trace_events: Annotated[List[TraceEvent], _resettable_list]
    total_tokens: Annotated[int, _resettable_int]


def new_turn_reset_fields() -> Dict[str, Any]:
    """在每轮全新对话开始时清空可累加/可残留状态（HITL resume 时不得调用）"""
    return {
        "clarification_answer": None,
        "clarification_question": None,
        "clarification_options": [],
        "clarified": False,
        "intent": None,
        "routing_reasoning": None,
        "sub_questions": [],
        "linked_tables": [],
        "schema_prompt": "",
        "rag_context": "",
        "rag_hits": [],
        "golden_examples": [],
        "sql_query": None,
        "sql_explanation": None,
        "sql_columns": [],
        "sql_result": [],
        "sql_row_count": 0,
        "sql_error": None,
        "guardrail_warnings": [],
        "guardrail_blocked": False,
        "retry_count": 0,
        "sanity_retried": False,
        "engine_used": None,
        "executed_code": None,
        "stdout": "",
        "stderr": "",
        "plots": [],
        "generated_files": [],
        "sandbox_mode": None,
        "file_profile": [],
        "stream_prompt_system": None,
        "stream_prompt_user": None,
        "charts": [],
        "insights": "",
        "executive_summary": "",
        "follow_up_questions": [],
        "used_metrics": [],
        "sub_results": {"__reset__": []},
        "trace_events": {"__reset__": []},
        "total_tokens": {"__reset__": 0},
    }
