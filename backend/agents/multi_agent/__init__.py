"""
多智能体数据分析系统
Multi-Agent Data Analysis System

提供 7 个专业智能体协作完成复杂数据分析任务
"""

from .base import (
    AgentRole,
    AgentContext,
    Message,
    MessageType,
    BaseAgent
)

from .agents import (
    PlannerAgent,
    ResearcherAgent,
    CoderAgent,
    ReviewerAgent,
    AnalystAgent,
    VisualizerAgent,
    ReporterAgent,
    create_agent
)

from .workflow import (
    MultiAgentWorkflow,
    MultiAgentWorkflowLite,
    WorkflowStatus
)

__all__ = [
    # 基础
    'AgentRole',
    'AgentContext',
    'Message',
    'MessageType',
    'BaseAgent',

    # 智能体
    'PlannerAgent',
    'ResearcherAgent',
    'CoderAgent',
    'ReviewerAgent',
    'AnalystAgent',
    'VisualizerAgent',
    'ReporterAgent',
    'create_agent',

    # 工作流
    'MultiAgentWorkflow',
    'MultiAgentWorkflowLite',
    'WorkflowStatus'
]

__version__ = "1.0.0"
__author__ = "Auto-BI Multi-Agent Team"
