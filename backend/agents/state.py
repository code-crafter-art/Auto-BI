from typing import TypedDict, List, Dict, Any, Optional

class AgentState(TypedDict):
    """
    LangGraph 状态空间定义
    """
    # 原始用户输入
    query: str

    # Router 节点输出
    intent: Optional[str]              # 意图标签 (data_analysis / chit_chat / re_chart / follow_up / schema_query / web_research)

    # RAG 节点输出
    rag_context: Optional[str]

    # Web Search 节点输出
    web_context: Optional[str]         # 联网搜索结果

    # Text2SQL 节点输出
    sql_query: Optional[str]

    # Executor 节点输出
    sql_result: Optional[List[Dict[str, Any]]]
    sql_error: Optional[str]
    retry_count: int                   # 自愈重试次数 (上限 3)

    # Validator 节点输出
    validation_feedback: Optional[str] # SQL 语义校验反馈，不为空表示不通过

    # Analyst 节点输出
    charts: Optional[List[Dict[str, Any]]]
    insights: Optional[str]

    # ReAct Agent 轨迹（调试 + 前端展示用）
    react_trace: Optional[List[Dict[str, Any]]]

    # === 新增字段 ===

    # 多轮对话历史: [{"role": "user"/"assistant", "query": "...", "sql_query": "...", "insights": "...", "intent": "..."}]
    history: Optional[List[Dict[str, Any]]]

    # 图表偏好: "bar" / "line" / "pie" 或 "auto"
    chart_preferences: Optional[str]
