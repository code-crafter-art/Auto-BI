"""
智能体核心框架
Multi-Agent Core Framework

提供：
1. 消息协议 - 智能体间通信标准
2. 上下文管理 - 共享数据与执行追踪
3. 智能体基类 - 标准接口与生命周期
4. 工具系统 - 可插拔的能力扩展
5. 工作流引擎 - 灵活的执行编排
"""

# 版本信息
__version__ = "2.0.0"
__author__ = "Auto-BI Team"

# ============================================
# 消息协议
# ============================================
from .message import (
    Message,
    MessageType,
    MessagePriority,
    AgentRole,
    create_task_message,
    create_result_message,
    create_feedback_message,
    create_broadcast_message
)

# ============================================
# 上下文管理
# ============================================
from .context import (
    AgentContext,
    DataStore,
    ExecutionStep,
    ExecutionStatus
)

# ============================================
# 智能体基类与注册
# ============================================
from .base import (
    BaseAgent,
    AgentCapability,
    AgentRegistry,
    register_agent,
    global_agent_registry
)

# ============================================
# 工具系统
# ============================================
from .tools import (
    BaseTool,
    ToolResult,
    ToolStatus,
    ToolRegistry,
    ToolContext,
    register_tool,
    global_tool_registry,
    call_tool,
    list_tools,
    get_tool_info
)

# ============================================
# 工作流引擎
# ============================================
from .workflow import (
    WorkflowStep,
    WorkflowDefinition,
    WorkflowResult,
    WorkflowEngine,
    WorkflowType,
    ExecutionStrategy,
    WorkflowTemplates
)

# ============================================
# 全部导出
# ============================================
__all__ = [
    # 消息协议
    "Message",
    "MessageType",
    "MessagePriority",
    "AgentRole",
    "create_task_message",
    "create_result_message",
    "create_feedback_message",
    "create_broadcast_message",

    # 上下文管理
    "AgentContext",
    "DataStore",
    "ExecutionStep",
    "ExecutionStatus",

    # 智能体基类
    "BaseAgent",
    "AgentCapability",
    "AgentRegistry",
    "register_agent",
    "global_agent_registry",

    # 工具系统
    "BaseTool",
    "ToolResult",
    "ToolStatus",
    "ToolRegistry",
    "ToolContext",
    "register_tool",
    "global_tool_registry",
    "call_tool",
    "list_tools",
    "get_tool_info",

    # 工作流引擎
    "WorkflowStep",
    "WorkflowDefinition",
    "WorkflowResult",
    "WorkflowEngine",
    "WorkflowType",
    "ExecutionStrategy",
    "WorkflowTemplates",
]
