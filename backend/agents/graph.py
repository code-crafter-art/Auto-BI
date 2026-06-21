from langgraph.graph import StateGraph, END
import logging

from agents.state import AgentState
from agents.nodes import (
    router_node, rag_node, web_search_node, text2sql_node, validator_node,
    executor_node, analyst_node,
)

logger = logging.getLogger(__name__)

# ─────────────────────────────────────────────
# 条件路由函数
# ─────────────────────────────────────────────

def route_after_router(state: AgentState) -> str:
    """
    根据意图动态路由：
    - chit_chat     → 直接结束
    - re_chart      → 跳转到 Analyst（复用已有数据）
    - follow_up     → 跳过 RAG，直入 Text2SQL
    - schema_query  → schema_node
    - web_research  → 先联网搜索，再走 RAG
    - data_analysis → 正常走 RAG 节点
    """
    intent = state.get("intent", "data_analysis")
    if intent == "chit_chat":
        return END
    elif intent == "re_chart":
        return "analyst_node"
    elif intent == "follow_up":
        return "text2sql_node"
    elif intent == "schema_query":
        return "schema_node"
    elif intent == "web_research":
        return "web_search_node"
    return "rag_node"


def route_after_validator(state: AgentState) -> str:
    """校验通过 → 执行；不通过且重试 < 3 → 回 Text2SQL 重写；超限 → 强制放行"""
    if state.get("validation_feedback"):
        if state.get("retry_count", 0) >= 3:
            logger.warning(f"  [Validator] 重试已达上限 ({state['retry_count']})，强制放行执行")
            return "executor_node"
        return "text2sql_node"
    return "executor_node"


def route_after_executor(state: AgentState) -> str:
    """自愈循环：执行出错且重试 < 3 次则打回"""
    if state.get("sql_error"):
        if state["retry_count"] < 3:
            return "text2sql_node"
        return END
    return "analyst_node"


# ─────────────────────────────────────────────
# Schema 查询节点（简单实现）
# ─────────────────────────────────────────────
def schema_node(state: AgentState) -> dict:
    """返回数据库表结构信息"""
    from services.data_profiler import data_profiler
    profile = data_profiler.get_profile_text()
    insights = (
        "以下是当前数据库中的表结构信息：\n\n"
        f"{profile}\n\n"
        "你可以基于以上结构提出具体的数据分析需求。"
    )
    return {
        "charts": [],
        "insights": insights,
        "sql_query": "-- 结构查询（仅展示信息）",
    }


# ─────────────────────────────────────────────
# 编译 LangGraph
# ─────────────────────────────────────────────
def compile_graph():
    workflow = StateGraph(AgentState)

    # 注册节点
    workflow.add_node("router_node", router_node)
    workflow.add_node("rag_node", rag_node)
    workflow.add_node("web_search_node", web_search_node)
    workflow.add_node("text2sql_node", text2sql_node)
    workflow.add_node("validator_node", validator_node)
    workflow.add_node("executor_node", executor_node)
    workflow.add_node("analyst_node", analyst_node)
    workflow.add_node("schema_node", schema_node)

    # 起始
    workflow.set_entry_point("router_node")

    # 动态路由
    workflow.add_conditional_edges(
        "router_node",
        route_after_router,
        {
            "rag_node": "rag_node",
            "web_search_node": "web_search_node",
            "text2sql_node": "text2sql_node",
            "analyst_node": "analyst_node",
            "schema_node": "schema_node",
            END: END,
        }
    )

    # 标准链路
    # web_search 之后直接进入 analyst_node，用搜索结果生成洞察，无需查数据库
    workflow.add_edge("web_search_node", "analyst_node")
    workflow.add_edge("rag_node", "text2sql_node")
    workflow.add_edge("text2sql_node", "validator_node")

    # Validator 条件分叉
    workflow.add_conditional_edges(
        "validator_node",
        route_after_validator,
        {"text2sql_node": "text2sql_node", "executor_node": "executor_node"}
    )

    # Executor 条件分叉（自愈 + 成功）
    workflow.add_conditional_edges(
        "executor_node",
        route_after_executor,
        {"text2sql_node": "text2sql_node", "analyst_node": "analyst_node", END: END}
    )

    # schema_node 和 analyst_node 都是终点
    workflow.add_edge("schema_node", END)
    workflow.add_edge("analyst_node", END)

    return workflow.compile()


app_graph = compile_graph()
