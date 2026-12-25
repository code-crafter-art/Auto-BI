"""
Auto-BI v3 强类型契约 (Pydantic v2)
统一覆盖：路由决策、SQL 生成、ECharts 图表、分析洞察、AG-UI 风格事件流
"""
from __future__ import annotations

from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, Field


IntentType = Literal[
    "sql_query",
    "file_analysis",
    "deep_analysis",
    "schema_query",
    "clarify",
    "chit_chat",
]


class RouteDecision(BaseModel):
    intent: IntentType = Field(..., description="分析路由意图")
    reasoning: str = Field(default="", description="简要路由依据（1句话）")
    needs_clarification: bool = Field(default=False, description="提问是否过于模糊以至于需要向用户确认口径")
    clarification_question: Optional[str] = Field(default=None, description="澄清问题")
    clarification_options: List[str] = Field(default_factory=list, description="2-4 个可直接点击的选项")
    sub_questions: List[str] = Field(default_factory=list, description="仅当 deep_analysis 时拆解的 2-4 个正交子问题")
    chart_preference: Optional[str] = Field(default="auto", description="用户偏好的图表类型")


class SQLGenerationOutput(BaseModel):
    sql: str = Field(..., description="纯粹的可执行单条只读 SELECT/WITH SQL 语句，不要 markdown 围栏")
    explanation: str = Field(default="", description="用一句话说明该 SQL 的查询口径")
    assumptions: List[str] = Field(default_factory=list, description="隐含假设列表")
    used_metrics: List[str] = Field(default_factory=list, description="引用的认证业务指标名")
    tables: List[str] = Field(default_factory=list, description="涉及的表或视图名")


class ChartSpec(BaseModel):
    type: Literal["bar", "line", "area", "pie", "scatter", "radar", "funnel", "treemap", "heatmap"] = Field(
        ..., description="最匹配数据形态的图表类型"
    )
    title: str = Field(..., description="简体中文图表标题")
    xAxis: Dict[str, Any] = Field(default_factory=dict)
    yAxis: Dict[str, Any] = Field(default_factory=dict)
    series: List[Dict[str, Any]] = Field(default_factory=list)
    tooltip: Dict[str, Any] = Field(default_factory=dict)
    legend: Dict[str, Any] = Field(default_factory=dict)


class ChartBindingSpec(BaseModel):
    """确定性图表绑定规范：LLM 仅选列与图型，真实数据数组由后端直接从 sql_result 填充，杜绝数值幻觉。"""
    type: Literal["bar", "line", "area", "pie", "scatter"] = Field(..., description="最匹配数据形态的图表类型")
    title: str = Field(..., description="简体中文图表标题")
    x_col: str = Field(..., description="类目/时间轴列名（必须完全匹配返回列）")
    y_cols: List[str] = Field(..., description="1-2 个数值列名（必须完全匹配返回列）")
    series_names: List[str] = Field(default_factory=list, description="可选的中文系列名")
    max_items: int = Field(default=20, description="最多展示的数据点数量")


class InsightReport(BaseModel):
    executive_summary: str = Field(..., description="1-2 句核心结论，必须带真实数据")
    key_findings: List[str] = Field(default_factory=list, description="3-5 条关键发现")
    recommendations: List[str] = Field(default_factory=list, description="2-4 条可执行业务建议")
    follow_up_questions: List[str] = Field(default_factory=list, description="3 个适合继续追问的问题")
    markdown_report: str = Field(..., description="完整简洁的中文 Markdown 分析报告（不含 Python 代码）")
    chart_specs: List[ChartBindingSpec] = Field(default_factory=list, description="优先输出列映射规范（由后端确定性填数）")
    charts: List[ChartSpec] = Field(default_factory=list, description="兜底 ECharts 配置")


# ── AG-UI 风格标准化 SSE 事件 ──
class AgentStreamEvent(BaseModel):
    type: Literal[
        "RUN_STARTED",
        "STEP_STARTED",
        "STEP_FINISHED",
        "TOOL_CALL_START",
        "TOOL_CALL_END",
        "TEXT_MESSAGE_CONTENT",
        "STATE_DELTA",
        "INTERRUPT",
        "ARTIFACT",
        "RUN_FINISHED",
        "RUN_ERROR",
    ]
    run_id: Optional[str] = None
    thread_id: Optional[str] = None
    step_name: Optional[str] = None
    message: Optional[str] = None
    payload: Dict[str, Any] = Field(default_factory=dict)
