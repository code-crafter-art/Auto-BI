"""
Auto-BI Agents Module

本模块包含：
1. core/ - 多智能体核心框架（v2.0 新架构）
2. builtin/ - 内置智能体（基于新架构实现）
3. multi_agent/ - 旧版多智能体实现（兼容保留）
"""

# 首先导入 core 模块
from .core import *
from .core import __version__

# 然后导入内置智能体（自动触发注册）
from .builtin.planner_agent import PlannerAgent
from .builtin.researcher_agent import ResearcherAgent
from .builtin.coder_agent import CoderAgent
from .builtin.reviewer_agent import ReviewerAgent
from .builtin.analyst_agent import AnalystAgent
from .builtin.visualizer_agent import VisualizerAgent
from .builtin.reporter_agent import ReporterAgent

# 导入全局注册器
from .core import global_agent_registry

__author__ = "Auto-BI Team"

__all__ = [
    # 核心框架
    "Message",
    "MessageType",
    "MessagePriority",
    "AgentRole",
    "AgentContext",
    "DataStore",
    "ExecutionStatus",
    "BaseAgent",
    "AgentCapability",
    "AgentRegistry",
    "register_agent",
    "global_agent_registry",
    "BaseTool",
    "ToolResult",
    "ToolStatus",
    "ToolContext",
    "register_tool",
    "global_tool_registry",
    "WorkflowStep",
    "WorkflowDefinition",
    "WorkflowResult",
    "WorkflowEngine",
    "WorkflowType",
    "ExecutionStrategy",
    "WorkflowTemplates",

    # 内置智能体
    "PlannerAgent",
    "ResearcherAgent",
    "CoderAgent",
    "ReviewerAgent",
    "AnalystAgent",
    "VisualizerAgent",
    "ReporterAgent",
]
