"""
兼容性入口：对外导出编译好的 LangGraph 图（无持久化同步版本供脚本使用，主服务请使用 agents.runtime.get_unified_graph）
"""
from agents.runtime import build_workflow

app_graph = build_workflow().compile()
