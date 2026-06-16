"""
多智能体系统基础模块
包含：Agent 基类、消息系统、上下文管理
"""
import json
import logging
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional, Callable

from agents.llm_setup import get_llm

logger = logging.getLogger(__name__)


class AgentRole(str, Enum):
    """智能体角色枚举"""
    PLANNER = "planner"           # 任务规划师
    RESEARCHER = "researcher"     # 数据检索员
    CODER = "coder"               # 代码工程师
    REVIEWER = "reviewer"         # 代码审查员
    ANALYST = "analyst"           # 数据分析师
    VISUALIZER = "visualizer"     # 可视化专家
    REPORTER = "reporter"         # 报告撰写人
    CRITIC = "critic"             # 质量评论家


class MessageType(str, Enum):
    """消息类型"""
    TASK = "task"                 # 任务分配
    RESULT = "result"             # 执行结果
    QUESTION = "question"         # 提问
    FEEDBACK = "feedback"         # 反馈
    ERROR = "error"               # 错误
    COMPLETE = "complete"         # 完成通知


@dataclass
class Message:
    """智能体间消息"""
    from_role: AgentRole
    to_role: AgentRole
    msg_type: MessageType
    content: Dict[str, Any]
    timestamp: float = field(default_factory=time.time)
    message_id: str = field(default="")

    def __post_init__(self):
        if not self.message_id:
            self.message_id = f"{self.from_role}_{int(self.timestamp * 1000)}"

    def to_dict(self) -> Dict:
        return {
            "from": self.from_role,
            "to": self.to_role,
            "type": self.msg_type,
            "content": self.content,
            "timestamp": self.timestamp,
            "id": self.message_id
        }

    def __str__(self):
        return f"[{self.from_role} → {self.to_role}] {self.msg_type}: {json.dumps(self.content, ensure_ascii=False)[:80]}"


class AgentContext:
    """智能体执行上下文"""

    def __init__(self):
        self.messages: List[Message] = []
        self.shared_data: Dict[str, Any] = {}
        self.execution_log: List[Dict] = []
        self.user_upload_dir: str = ""
        self.user_generated_dir: str = ""
        self.user_id: int = 0
        self.original_query: str = ""

    def add_message(self, message: Message):
        """添加消息"""
        self.messages.append(message)
        logger.info(f"📨 {message}")

    def get_messages_by_role(self, role: AgentRole) -> List[Message]:
        """获取发给指定角色的消息"""
        return [m for m in self.messages if m.to_role == role]

    def get_latest_result(self, role: AgentRole) -> Optional[Dict]:
        """获取某个角色的最新执行结果"""
        messages = [m for m in self.messages
                   if m.from_role == role and m.msg_type == MessageType.RESULT]
        return messages[-1].content if messages else None

    def log_execution(self, role: AgentRole, action: str, status: str, detail: str = ""):
        """记录执行日志"""
        self.execution_log.append({
            "role": role,
            "action": action,
            "status": status,
            "detail": detail,
            "timestamp": time.time()
        })
        emoji = "✅" if status == "success" else "⚠️" if status == "warning" else "❌"
        logger.info(f"{emoji} [{role}] {action}: {detail[:100]}")

    def set_data(self, key: str, value: Any):
        """设置共享数据"""
        self.shared_data[key] = value

    def get_data(self, key: str, default: Any = None) -> Any:
        """获取共享数据"""
        return self.shared_data.get(key, default)


class BaseAgent(ABC):
    """智能体基类"""

    def __init__(self, role: AgentRole, context: AgentContext):
        self.role = role
        self.context = context
        self.llm = get_llm()
        self.max_retries = 3
        self.execution_count = 0

    @abstractmethod
    async def execute(self, input_data: Dict[str, Any]) -> Dict[str, Any]:
        """执行任务 - 子类必须实现"""
        pass

    async def run(self, input_data: Dict[str, Any]) -> Dict[str, Any]:
        """运行入口 - 包含重试和错误处理"""
        self.execution_count += 1
        start_time = time.time()

        try:
            self.context.log_execution(
                self.role,
                "start_execution",
                "running",
                f"第 {self.execution_count} 次执行"
            )

            result = await self.execute(input_data)

            duration = time.time() - start_time
            self.context.log_execution(
                self.role,
                "complete_execution",
                "success",
                f"耗时 {duration:.2f}s"
            )

            # 发送完成消息
            self.context.add_message(Message(
                from_role=self.role,
                to_role=AgentRole.PLANNER,
                msg_type=MessageType.RESULT,
                content=result
            ))

            return result

        except Exception as e:
            logger.error(f"[{self.role}] 执行失败: {e}", exc_info=True)
            self.context.log_execution(
                self.role,
                "execution_failed",
                "error",
                str(e)
            )

            # 发送错误消息
            self.context.add_message(Message(
                from_role=self.role,
                to_role=AgentRole.PLANNER,
                msg_type=MessageType.ERROR,
                content={"error": str(e), "input": input_data}
            ))

            raise

    def get_conversation_history(self, target_role: Optional[AgentRole] = None) -> str:
        """获取对话历史，用于 LLM 上下文"""
        if target_role:
            messages = [m for m in self.context.messages
                       if m.from_role == target_role or m.to_role == target_role]
        else:
            messages = self.context.messages[-10:]  # 最近 10 条

        history = []
        for msg in messages:
            content_preview = json.dumps(msg.content, ensure_ascii=False)[:200]
            history.append(f"{msg.from_role.value} → {msg.to_role.value} [{msg.msg_type}]: {content_preview}")

        return "\n".join(history)

    def llm_invoke(self, system_prompt: str, user_prompt: str, json_mode: bool = False) -> str:
        """调用 LLM"""
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt}
        ]

        response = self.llm.invoke(messages)
        content = response.content if hasattr(response, 'content') else str(response)

        if json_mode:
            # 清理 markdown 代码块标记
            content = content.replace("```json", "").replace("```", "").strip()

        return content
