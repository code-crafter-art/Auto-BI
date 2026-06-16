"""
上下文管理系统 - 智能体执行环境的核心
支持：数据共享、状态管理、执行追踪、持久化存储
"""
from __future__ import annotations

import json
import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Set, Callable, TypeVar, Generic
from collections import defaultdict
from enum import Enum, auto

from .message import Message, AgentRole, MessageType


class ExecutionStatus(Enum):
    """执行状态"""
    PENDING = "pending"
    RUNNING = "running"
    PAUSED = "paused"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


T = TypeVar('T')


class DataStore(Generic[T]):
    """
    类型安全的数据存储
    支持：命名空间、版本控制、变更监听
    """
    def __init__(self, namespace: str = "default"):
        self.namespace = namespace
        self._data: Dict[str, T] = {}
        self._versions: Dict[str, List[tuple[float, T]]] = defaultdict(list)
        self._listeners: Dict[str, List[Callable[[str, T, T], None]]] = defaultdict(list)

    def get(self, key: str, default: T = None) -> T:
        """获取数据"""
        return self._data.get(key, default)

    def set(self, key: str, value: T, track_version: bool = True) -> None:
        """设置数据"""
        old_value = self._data.get(key)
        self._data[key] = value

        # 版本追踪
        if track_version:
            self._versions[key].append((time.time(), value))

        # 通知监听器
        if key in self._listeners:
            for listener in self._listeners[key]:
                listener(key, old_value, value)

    def has(self, key: str) -> bool:
        """检查是否存在键"""
        return key in self._data

    def delete(self, key: str) -> None:
        """删除键"""
        if key in self._data:
            del self._data[key]

    def keys(self) -> List[str]:
        """获取所有键"""
        return list(self._data.keys())

    def values(self) -> List[T]:
        """获取所有值"""
        return list(self._data.values())

    def items(self) -> Dict[str, T]:
        """获取所有键值对"""
        return self._data.copy()

    def add_listener(self, key: str, callback: Callable[[str, T, T], None]) -> None:
        """添加数据变更监听器"""
        self._listeners[key].append(callback)

    def get_versions(self, key: str) -> List[tuple[float, T]]:
        """获取键的历史版本"""
        return self._versions.get(key, []).copy()

    def to_dict(self) -> Dict[str, Any]:
        """序列化"""
        return {
            "namespace": self.namespace,
            "data": self._data.copy(),
            "versions": {k: list(v) for k, v in self._versions.items()}
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'DataStore':
        """反序列化"""
        store = cls(data['namespace'])
        store._data = data.get('data', {})
        store._versions = defaultdict(list, data.get('versions', {}))
        return store


@dataclass
class ExecutionStep:
    """执行步骤记录"""
    step_id: str
    role: AgentRole
    action: str
    status: ExecutionStatus
    start_time: float
    end_time: Optional[float] = None
    result: Optional[Dict[str, Any]] = None
    error: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)

    @property
    def duration(self) -> Optional[float]:
        """执行时长"""
        if self.end_time and self.start_time:
            return self.end_time - self.start_time
        return None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "step_id": self.step_id,
            "role": self.role.value,
            "action": self.action,
            "status": self.status.value,
            "start_time": self.start_time,
            "end_time": self.end_time,
            "duration": self.duration,
            "result": self.result,
            "error": self.error,
            "metadata": self.metadata
        }


class AgentContext:
    """
    智能体执行上下文 - 所有智能体共享的环境

    核心功能：
    1. 消息总线 - 智能体间通信
    2. 数据存储 - 共享数据、版本控制
    3. 执行追踪 - 完整的执行轨迹
    4. 用户信息 - 当前用户的环境配置
    5. 工作流状态 - 当前工作流状态管理
    """

    def __init__(
        self,
        workflow_id: Optional[str] = None,
        user_id: int = 0,
        upload_dir: str = "",
        generated_dir: str = ""
    ):
        # 工作流标识
        self.workflow_id = workflow_id or f"wf_{uuid.uuid4().hex[:8]}"
        self.created_at = time.time()

        # 用户环境
        self.user_id = user_id
        self.upload_dir = upload_dir
        self.generated_dir = generated_dir

        # 消息总线
        self.messages: List[Message] = []
        self._message_listeners: List[Callable[[Message], None]] = []

        # 数据存储（按命名空间）
        self._stores: Dict[str, DataStore] = {
            "shared": DataStore("shared"),        # 全局共享数据
            "files": DataStore("files"),          # 文件相关数据
            "analysis": DataStore("analysis"),    # 分析结果
            "results": DataStore("results"),      # 最终结果
        }

        # 执行追踪
        self.execution_steps: List[ExecutionStep] = []
        self._current_step: Optional[ExecutionStep] = None

        # 工作流状态
        self.status = ExecutionStatus.PENDING
        self.current_agent: Optional[AgentRole] = None
        self.error_count: Dict[AgentRole, int] = defaultdict(int)
        self.max_retries = 3

        # 用户原始查询
        self.original_query: str = ""
        self.selected_files: List[str] = []

        # 元数据
        self.metadata: Dict[str, Any] = {}

    # ============================================
    # 消息总线方法
    # ============================================

    def send_message(self, message: Message) -> None:
        """发送消息"""
        self.messages.append(message)

        # 通知所有监听器
        for listener in self._message_listeners:
            listener(message)

    def add_message_listener(self, callback: Callable[[Message], None]) -> None:
        """添加消息监听器"""
        self._message_listeners.append(callback)

    def get_messages_by_role(self, role: AgentRole) -> List[Message]:
        """获取发给指定角色的所有消息"""
        return [
            m for m in self.messages
            if m.to_role == role or m.to_role == AgentRole.ANY
        ]

    def get_messages_by_type(self, msg_type: MessageType) -> List[Message]:
        """获取指定类型的消息"""
        return [m for m in self.messages if m.msg_type == msg_type]

    def get_conversation(self, conversation_id: str) -> List[Message]:
        """获取指定会话的所有消息"""
        return [m for m in self.messages if m.conversation_id == conversation_id]

    def get_latest_result(self, role: AgentRole) -> Optional[Dict[str, Any]]:
        """获取某个角色的最新执行结果"""
        results = [
            m.content for m in self.messages
            if m.from_role == role and m.msg_type == MessageType.TASK_COMPLETE
        ]
        return results[-1] if results else None

    # ============================================
    # 数据存储方法
    # ============================================

    def get_store(self, namespace: str = "shared") -> DataStore:
        """获取命名空间的数据存储"""
        if namespace not in self._stores:
            self._stores[namespace] = DataStore(namespace)
        return self._stores[namespace]

    def set_shared(self, key: str, value: Any) -> None:
        """设置共享数据"""
        self.get_store("shared").set(key, value)

    def get_shared(self, key: str, default: Any = None) -> Any:
        """获取共享数据"""
        return self.get_store("shared").get(key, default)

    def set_analysis_result(self, key: str, value: Any) -> None:
        """设置分析结果"""
        self.get_store("analysis").set(key, value)

    def get_analysis_result(self, key: str, default: Any = None) -> Any:
        """获取分析结果"""
        return self.get_store("analysis").get(key, default)

    # ============================================
    # 执行追踪方法
    # ============================================

    def start_step(self, role: AgentRole, action: str) -> str:
        """开始一个执行步骤"""
        step_id = f"step_{len(self.execution_steps) + 1}"

        step = ExecutionStep(
            step_id=step_id,
            role=role,
            action=action,
            status=ExecutionStatus.RUNNING,
            start_time=time.time()
        )

        self.execution_steps.append(step)
        self._current_step = step
        self.current_agent = role

        return step_id

    def complete_step(
        self,
        step_id: str,
        success: bool = True,
        result: Optional[Dict[str, Any]] = None,
        error: str = "",
        metadata: Optional[Dict[str, Any]] = None
    ) -> None:
        """完成一个执行步骤"""
        for step in self.execution_steps:
            if step.step_id == step_id:
                step.status = ExecutionStatus.COMPLETED if success else ExecutionStatus.FAILED
                step.end_time = time.time()
                step.result = result
                step.error = error
                if metadata:
                    step.metadata.update(metadata)
                break

        self._current_step = None
        self.current_agent = None

    def get_step(self, step_id: str) -> Optional[ExecutionStep]:
        """获取指定步骤"""
        for step in self.execution_steps:
            if step.step_id == step_id:
                return step
        return None

    def get_duration(self) -> Optional[float]:
        """获取总执行时长"""
        if not self.execution_steps:
            return None

        first_start = min(s.start_time for s in self.execution_steps)
        last_end = max(s.end_time or time.time() for s in self.execution_steps)
        return last_end - first_start

    # ============================================
    # 错误处理与重试
    # ============================================

    def record_error(self, role: AgentRole) -> int:
        """记录角色错误并返回当前错误次数"""
        self.error_count[role] += 1
        return self.error_count[role]

    def can_retry(self, role: AgentRole) -> bool:
        """检查是否可以重试"""
        return self.error_count[role] < self.max_retries

    # ============================================
    # 序列化与持久化
    # ============================================

    def to_dict(self) -> Dict[str, Any]:
        """序列化为字典（用于持久化）"""
        return {
            "workflow_id": self.workflow_id,
            "created_at": self.created_at,
            "user_id": self.user_id,
            "upload_dir": self.upload_dir,
            "generated_dir": self.generated_dir,
            "original_query": self.original_query,
            "selected_files": self.selected_files,
            "status": self.status.value,
            "execution_steps": [s.to_dict() for s in self.execution_steps],
            "stores": {name: store.to_dict() for name, store in self._stores.items()},
            "messages": [m.to_dict() for m in self.messages],
            "metadata": self.metadata,
            "error_counts": {k.value: v for k, v in self.error_count.items()}
        }

    def to_json(self, indent: int = 2) -> str:
        """序列化为 JSON"""
        return json.dumps(self.to_dict(), ensure_ascii=False, indent=indent)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'AgentContext':
        """从字典反序列化"""
        ctx = cls(
            workflow_id=data['workflow_id'],
            user_id=data['user_id'],
            upload_dir=data['upload_dir'],
            generated_dir=data['generated_dir']
        )
        ctx.created_at = data['created_at']
        ctx.original_query = data['original_query']
        ctx.selected_files = data['selected_files']
        ctx.status = ExecutionStatus(data['status'])
        ctx.metadata = data.get('metadata', {})

        # 恢复执行步骤
        # (此处省略完整恢复逻辑，完整实现需要更多处理)

        return ctx

    # ============================================
    # 状态管理
    # ============================================

    def mark_running(self) -> None:
        """标记为运行中"""
        self.status = ExecutionStatus.RUNNING

    def mark_completed(self) -> None:
        """标记为完成"""
        self.status = ExecutionStatus.COMPLETED

    def mark_failed(self, error: str = "") -> None:
        """标记为失败"""
        self.status = ExecutionStatus.FAILED
        self.metadata['last_error'] = error

    def is_completed(self) -> bool:
        return self.status == ExecutionStatus.COMPLETED

    def is_failed(self) -> bool:
        return self.status == ExecutionStatus.FAILED

    # ============================================
    # 便捷方法
    # ============================================

    def summary(self) -> Dict[str, Any]:
        """获取上下文摘要"""
        total_duration = self.get_duration()
        completed_steps = sum(
            1 for s in self.execution_steps
            if s.status == ExecutionStatus.COMPLETED
        )

        return {
            "workflow_id": self.workflow_id,
            "status": self.status.value,
            "duration_seconds": round(total_duration, 2) if total_duration else None,
            "total_steps": len(self.execution_steps),
            "completed_steps": completed_steps,
            "total_messages": len(self.messages),
            "selected_files": self.selected_files,
            "has_error": any(s.status == ExecutionStatus.FAILED for s in self.execution_steps)
        }

    def __repr__(self) -> str:
        summary = self.summary()
        return (
            f"AgentContext(id={self.workflow_id}, "
            f"status={self.status.value}, "
            f"steps={summary['total_steps']}, "
            f"messages={summary['total_messages']})"
        )
