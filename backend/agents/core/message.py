"""
消息协议 - 定义智能体间通信的数据结构
所有智能体间的通信都遵循此协议，确保可扩展、可追踪、可审计
"""
from __future__ import annotations

import json
import time
from dataclasses import dataclass, field, asdict
from enum import Enum, auto
from typing import Any, Dict, Optional, Set, List


class MessageType(Enum):
    """消息类型枚举"""
    # 任务类
    TASK_ASSIGN = auto()          # 任务分配
    TASK_ACCEPT = auto()          # 任务接收
    TASK_PROGRESS = auto()        # 任务进度更新
    TASK_COMPLETE = auto()        # 任务完成
    TASK_FAILED = auto()          # 任务失败

    # 查询类
    QUERY = auto()                # 查询信息
    QUERY_RESPONSE = auto()       # 查询响应

    # 协作类
    REQUEST_HELP = auto()         # 请求其他智能体帮助
    PROVIDE_HELP = auto()         # 提供帮助
    FEEDBACK = auto()             # 反馈/建议
    CONFIRMATION = auto()         # 确认请求
    CONFIRM_RESPONSE = auto()     # 确认响应

    # 数据类
    DATA_PROVIDED = auto()        # 提供数据
    DATA_REQUESTED = auto()       # 请求数据

    # 系统类
    SYSTEM_NOTIFICATION = auto()  # 系统通知
    ERROR = auto()                # 错误报告
    HEARTBEAT = auto()            # 心跳检测

    # 控制流
    WORKFLOW_START = auto()       # 工作流开始
    WORKFLOW_PAUSE = auto()       # 工作流暂停
    WORKFLOW_RESUME = auto()      # 工作流恢复
    WORKFLOW_COMPLETE = auto()    # 工作流完成


class AgentRole(str, Enum):
    """智能体角色枚举 - 可无限扩展"""
    # 核心智能体
    PLANNER = "planner"           # 规划师
    ORCHESTRATOR = "orchestrator" # 协调者（总控）

    # 数据处理智能体
    RESEARCHER = "researcher"     # 检索员
    DATA_CLEANER = "data_cleaner" # 数据清洗员
    DATA_VALIDATOR = "data_validator" # 数据验证员

    # 分析智能体
    CODER = "coder"               # 代码工程师
    REVIEWER = "reviewer"         # 代码审查员
    ANALYST = "analyst"           # 数据分析师
    STATISTICIAN = "statistician" # 统计学家
    DATA_SCIENTIST = "data_scientist" # 数据科学家

    # 输出智能体
    VISUALIZER = "visualizer"     # 可视化专家
    REPORTER = "reporter"         # 报告官
    STORY_TELLER = "story_teller" # 故事叙述者

    # 专业领域智能体
    FINANCIAL_ANALYST = "financial_analyst" # 财务分析师
    MARKETING_ANALYST = "marketing_analyst" # 营销分析师
    RISK_ANALYST = "risk_analyst" # 风险分析师

    # 辅助智能体
    CRITIC = "critic"             # 评论家
    DEBUGGER = "debugger"         # 调试专家
    SECURITY_AUDITOR = "security_auditor" # 安全审计员
    TRANSLATOR = "translator"     # 翻译官

    # 用户代理
    USER_PROXY = "user_proxy"     # 用户代理（与用户交互）

    # 特殊角色
    ANY = "any"                   # 广播消息，任何智能体都可以接收


class MessagePriority(Enum):
    """消息优先级"""
    LOW = 10
    NORMAL = 20
    HIGH = 30
    CRITICAL = 40


@dataclass
class Message:
    """
    智能体间通信消息

    设计原则：
    1. 可追溯：每个消息有唯一ID，记录来源和去向
    2. 可扩展：content字段是字典，可以添加任意内容
    3. 可审计：记录完整的时间戳
    4. 类型安全：枚举类型确保消息格式统一
    """
    msg_id: str
    from_role: AgentRole
    to_role: AgentRole
    msg_type: MessageType
    content: Dict[str, Any] = field(default_factory=dict)

    # 元数据
    timestamp: float = field(default_factory=time.time)
    priority: MessagePriority = MessagePriority.NORMAL
    conversation_id: str = ""
    parent_msg_id: Optional[str] = None  # 用于关联回复
    in_reply_to: Optional[str] = None   # 回复哪个消息

    # 路由和处理
    requires_ack: bool = False  # 是否需要确认收到
    required_roles: Set[AgentRole] = field(default_factory=set)

    def __post_init__(self):
        """初始化后自动生成消息ID"""
        if not self.msg_id:
            self.msg_id = f"{self.from_role.value}_{int(self.timestamp * 1000000)}"

    def to_dict(self) -> Dict[str, Any]:
        """转换为字典（用于序列化）"""
        data = asdict(self)
        # 转换枚举为字符串
        data['from_role'] = self.from_role.value
        data['to_role'] = self.to_role.value
        data['msg_type'] = self.msg_type.value
        data['priority'] = self.priority.value
        data['required_roles'] = [r.value for r in self.required_roles]
        return data

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'Message':
        """从字典反序列化"""
        data = data.copy()
        data['from_role'] = AgentRole(data['from_role'])
        data['to_role'] = AgentRole(data['to_role'])
        data['msg_type'] = MessageType(data['msg_type'])
        data['priority'] = MessagePriority(data['priority'])
        data['required_roles'] = {AgentRole(r) for r in data['required_roles']}
        return cls(**data)

    def to_json(self) -> str:
        """转换为 JSON 字符串"""
        return json.dumps(self.to_dict(), ensure_ascii=False, indent=2)

    @classmethod
    def from_json(cls, json_str: str) -> 'Message':
        """从 JSON 字符串解析"""
        return cls.from_dict(json.loads(json_str))

    def create_reply(
        self,
        msg_type: MessageType,
        content: Dict[str, Any],
        priority: Optional[MessagePriority] = None
    ) -> 'Message':
        """创建回复消息"""
        return Message(
            msg_id="",  # 自动生成
            from_role=self.to_role,
            to_role=self.from_role,
            msg_type=msg_type,
            content=content,
            conversation_id=self.conversation_id,
            parent_msg_id=self.msg_id,
            in_reply_to=self.msg_id,
            priority=priority or self.priority,
            timestamp=time.time()
        )

    def __str__(self) -> str:
        """可读的字符串表示"""
        content_preview = json.dumps(self.content, ensure_ascii=False)[:50]
        if len(self.content) > 50:
            content_preview += "..."
        return (
            f"[{self.timestamp:.3f}] {self.from_role.value} → {self.to_role.value} "
            f"({self.msg_type.name}): {content_preview}"
        )

    def __repr__(self) -> str:
        return self.__str__()


# 便捷的消息创建函数

def create_task_message(
    from_role: AgentRole,
    to_role: AgentRole,
    task_description: str,
    task_id: str = "",
    task_params: Optional[Dict[str, Any]] = None,
    priority: MessagePriority = MessagePriority.NORMAL
) -> Message:
    """创建任务分配消息"""
    return Message(
        msg_id="",
        from_role=from_role,
        to_role=to_role,
        msg_type=MessageType.TASK_ASSIGN,
        content={
            "task_description": task_description,
            "task_id": task_id,
            "params": task_params or {}
        },
        priority=priority
    )


def create_result_message(
    from_role: AgentRole,
    to_role: AgentRole,
    task_id: str,
    success: bool,
    result: Any = None,
    error: str = "",
    summary: str = ""
) -> Message:
    """创建任务完成消息"""
    return Message(
        msg_id="",
        from_role=from_role,
        to_role=to_role,
        msg_type=MessageType.TASK_COMPLETE if success else MessageType.TASK_FAILED,
        content={
            "task_id": task_id,
            "success": success,
            "result": result,
            "error": error,
            "summary": summary
        }
    )


def create_feedback_message(
    from_role: AgentRole,
    to_role: AgentRole,
    target_msg_id: str,
    feedback: str,
    feedback_type: str = "suggestion",  # suggestion / correction / praise
    rating: Optional[int] = None
) -> Message:
    """创建反馈消息"""
    return Message(
        msg_id="",
        from_role=from_role,
        to_role=to_role,
        msg_type=MessageType.FEEDBACK,
        content={
            "target_msg_id": target_msg_id,
            "feedback": feedback,
            "feedback_type": feedback_type,
            "rating": rating
        }
    )


def create_broadcast_message(
    from_role: AgentRole,
    msg_type: MessageType,
    content: Dict[str, Any],
    priority: MessagePriority = MessagePriority.NORMAL
) -> Message:
    """创建广播消息（给所有智能体）"""
    return Message(
        msg_id="",
        from_role=from_role,
        to_role=AgentRole.ANY,
        msg_type=msg_type,
        content=content,
        priority=priority
    )
