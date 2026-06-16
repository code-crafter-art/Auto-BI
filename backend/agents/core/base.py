"""
智能体基类 - 所有智能体的父类
定义了智能体的标准接口、生命周期、工具调用能力
"""
from __future__ import annotations

import abc
import asyncio
import logging
from typing import Any, Dict, List, Optional, Type, TypeVar, Callable
from dataclasses import dataclass, field

from .message import Message, AgentRole, MessageType, create_result_message
from .context import AgentContext, ExecutionStatus

T = TypeVar('T', bound='BaseAgent')

logger = logging.getLogger(__name__)


@dataclass
class AgentCapability:
    """智能体能力描述"""
    name: str
    description: str
    version: str = "1.0.0"
    tags: List[str] = field(default_factory=list)
    is_available: bool = True

    def __str__(self) -> str:
        return f"{self.name} v{self.version}: {self.description}"


class BaseAgent(abc.ABC):
    """
    智能体抽象基类

    设计原则：
    1. 单一职责：每个智能体只做一件事，做到最好
    2. 标准接口：所有智能体遵循相同的执行协议
    3. 可观测：所有操作都可追踪、可审计
    4. 可重试：内置错误处理和重试机制
    5. 可扩展：支持动态添加能力和工具
    """

    # 类级别配置（子类可以覆盖）
    role: AgentRole
    description: str = ""
    max_retries: int = 3
    timeout_seconds: int = 120

    def __init__(self, context: AgentContext):
        self.context = context
        self.capabilities: List[AgentCapability] = []
        self.tools: Dict[str, Callable] = {}
        self.step_id: Optional[str] = None

        # 性能统计
        self.execution_count = 0
        self.total_execution_time = 0.0

        # 注册能力
        self._register_capabilities()

    # ============================================
    # 核心接口（子类必须实现）
    # ============================================

    @abc.abstractmethod
    async def execute(self, input_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        执行智能体的核心逻辑

        Args:
            input_data: 输入数据字典，包含任务需要的所有参数

        Returns:
            执行结果字典，包含以下标准字段：
            - success: bool - 是否成功
            - summary: str - 人类可读的执行摘要
            - result: Any - 结构化结果数据
            - next_steps: List[str] - 建议的后续步骤（可选）
            - warnings: List[str] - 警告信息（可选）
        """
        pass

    # ============================================
    # 标准运行流程（模板方法模式）
    # ============================================

    async def run(self, input_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        标准运行入口，包含完整的生命周期管理
        子类不需要重写此方法，只需重写 execute()
        """
        self.execution_count += 1
        start_time = 0.0

        try:
            # 1. 开始执行步骤
            start_time = self.context.start_step(self.role, self.description)
            self.step_id = start_time  # 实际是 step_id，用变量名保持兼容
            logger.info(f"🚀 [{self.role.value}] 开始执行: {self.description}")

            # 2. 前置钩子
            await self.before_execute(input_data)

            # 3. 核心执行（带超时保护）
            result = await asyncio.wait_for(
                self.execute(input_data),
                timeout=self.timeout_seconds
            )

            # 4. 后置钩子
            result = await self.after_execute(input_data, result)

            # 5. 标记完成
            self.context.complete_step(
                self.step_id,
                success=True,
                result=result
            )

            # 6. 发送完成消息
            self._send_completion_message(result)

            logger.info(f"✅ [{self.role.value}] 执行成功")
            return result

        except asyncio.TimeoutError:
            error_msg = f"执行超时（>{self.timeout_seconds}s）"
            return await self._handle_error(input_data, TimeoutError(error_msg))

        except Exception as e:
            logger.error(f"❌ [{self.role.value}] 执行失败: {e}", exc_info=True)
            return await self._handle_error(input_data, e)

        finally:
            if start_time > 0:
                elapsed = time.time() - start_time
                self.total_execution_time += elapsed
                logger.info(f"⏱️  [{self.role.value}] 耗时: {elapsed:.2f}s")

    # ============================================
    # 生命周期钩子（子类可以选择性重写）
    # ============================================

    async def before_execute(self, input_data: Dict[str, Any]) -> None:
        """执行前钩子 - 可以进行数据验证、初始化等"""
        pass

    async def after_execute(
        self,
        input_data: Dict[str, Any],
        result: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        执行后钩子 - 可以进行结果后处理、验证等
        必须返回结果字典（可以修改原始结果）
        """
        return result

    async def on_error(self, error: Exception, input_data: Dict[str, Any]) -> None:
        """错误发生时的钩子 - 可以进行自定义错误处理"""
        pass

    # ============================================
    # 能力注册与管理
    # ============================================

    def _register_capabilities(self) -> None:
        """注册智能体的能力（子类可以重写）"""
        # 默认注册一个基础能力
        self.add_capability(AgentCapability(
            name="base_execution",
            description="基础执行能力"
        ))

    def add_capability(self, capability: AgentCapability) -> None:
        """添加能力"""
        self.capabilities.append(capability)

    def get_capabilities(self) -> List[AgentCapability]:
        """获取所有能力"""
        return self.capabilities.copy()

    def has_capability(self, capability_name: str) -> bool:
        """检查是否具有某能力"""
        return any(c.name == capability_name for c in self.capabilities)

    # ============================================
    # 工具调用支持
    # ============================================

    def register_tool(self, name: str, tool_func: Callable) -> None:
        """注册可用工具"""
        self.tools[name] = tool_func

    def call_tool(self, tool_name: str, **kwargs) -> Any:
        """调用注册的工具"""
        if tool_name not in self.tools:
            raise ValueError(f"工具不存在: {tool_name}，可用工具: {list(self.tools.keys())}")
        return self.tools[tool_name](**kwargs)

    # ============================================
    # LLM 调用封装（避免重复代码）
    # ============================================

    def _llm_invoke(
        self,
        system_prompt: str,
        user_prompt: str,
        json_mode: bool = False
    ) -> str:
        """
        调用 LLM 的便捷方法
        注意：需要 agents.llm_setup.get_llm 可用
        """
        from agents.llm_setup import get_llm

        llm = get_llm()
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt}
        ]

        response = llm.invoke(messages)
        content = response.content if hasattr(response, 'content') else str(response)

        if json_mode:
            # 清理 markdown 代码块标记
            content = content.replace("```json", "").replace("```", "").strip()

        return content

    # ============================================
    # 内部方法
    # ============================================

    async def _handle_error(self, input_data: Dict[str, Any], error: Exception) -> Dict[str, Any]:
        """统一错误处理"""
        # 调用错误钩子
        await self.on_error(error, input_data)

        # 记录错误
        error_count = self.context.record_error(self.role)

        # 构建错误结果
        result = {
            "success": False,
            "error": str(error),
            "error_type": type(error).__name__,
            "error_count": error_count,
            "can_retry": self.context.can_retry(self.role),
            "summary": f"执行失败: {error}"
        }

        # 标记步骤失败
        if self.step_id:
            self.context.complete_step(
                self.step_id,
                success=False,
                error=str(error)
            )

        # 发送错误消息
        self.context.send_message(create_result_message(
            from_role=self.role,
            to_role=AgentRole.ORCHESTRATOR,
            task_id="",
            success=False,
            error=str(error),
            summary=str(error)
        ))

        return result

    def _send_completion_message(self, result: Dict[str, Any]) -> None:
        """发送任务完成消息"""
        self.context.send_message(create_result_message(
            from_role=self.role,
            to_role=AgentRole.ORCHESTRATOR,
            task_id="",
            success=result.get("success", True),
            result=result,
            summary=result.get("summary", "任务完成")
        ))

    # ============================================
    # 统计信息
    # ============================================

    def get_stats(self) -> Dict[str, Any]:
        """获取智能体执行统计"""
        avg_time = (
            self.total_execution_time / self.execution_count
            if self.execution_count > 0
            else 0.0
        )
        return {
            "role": self.role.value,
            "execution_count": self.execution_count,
            "total_execution_time": round(self.total_execution_time, 2),
            "avg_execution_time": round(avg_time, 2),
            "capabilities": [str(c) for c in self.capabilities],
            "tools": list(self.tools.keys())
        }

    def __str__(self) -> str:
        return f"{self.__class__.__name__}(role={self.role.value})"

    def __repr__(self) -> str:
        return self.__str__()


# ============================================
# 智能体工厂与注册表
# ============================================

class AgentRegistry:
    """
    智能体注册中心 - 可插拔架构的核心
    新增智能体只需要注册，不需要修改现有代码
    """

    def __init__(self):
        self._agents: Dict[AgentRole, Type[BaseAgent]] = {}
        self._configs: Dict[AgentRole, Dict[str, Any]] = {}

    def register(
        self,
        role: AgentRole,
        agent_class: Type[BaseAgent],
        **config
    ) -> None:
        """
        注册智能体类

        Args:
            role: 智能体角色
            agent_class: 智能体类（不是实例）
            **config: 配置参数（如 timeout、max_retries 等）
        """
        if not issubclass(agent_class, BaseAgent):
            raise ValueError(f"{agent_class} 必须继承自 BaseAgent")

        self._agents[role] = agent_class
        self._configs[role] = config
        logger.info(f"✅ 已注册智能体: {role.value}")

    def unregister(self, role: AgentRole) -> None:
        """注销智能体"""
        if role in self._agents:
            del self._agents[role]
            if role in self._configs:
                del self._configs[role]
            logger.info(f"♻️ 已注销智能体: {role.value}")

    def create(self, role: AgentRole, context: AgentContext) -> BaseAgent:
        """
        创建智能体实例

        Args:
            role: 智能体角色
            context: 执行上下文

        Returns:
            智能体实例
        """
        if role not in self._agents:
            raise ValueError(f"未知的智能体角色: {role}，已注册: {list(self._agents.keys())}")

        agent_class = self._agents[role]
        config = self._configs.get(role, {})

        # 创建实例
        agent = agent_class(context)

        # 应用配置
        if 'timeout' in config:
            agent.timeout_seconds = config['timeout']
        if 'max_retries' in config:
            agent.max_retries = config['max_retries']

        return agent

    def is_registered(self, role: AgentRole) -> bool:
        """检查角色是否已注册"""
        return role in self._agents

    def get_registered_roles(self) -> List[AgentRole]:
        """获取所有已注册的角色"""
        return list(self._agents.keys())

    def get_agent_class(self, role: AgentRole) -> Optional[Type[BaseAgent]]:
        """获取智能体类"""
        return self._agents.get(role)

    def __len__(self) -> int:
        return len(self._agents)

    def __contains__(self, role: AgentRole) -> bool:
        return role in self._agents


# 全局智能体注册中心
global_agent_registry = AgentRegistry()


# 装饰器：便捷的注册方式
def register_agent(role: AgentRole, **config) -> Callable[[Type[T]], Type[T]]:
    """
    装饰器：注册智能体类

    使用示例:
        @register_agent(AgentRole.PLANNER)
        class PlannerAgent(BaseAgent):
            pass
    """
    def decorator(agent_class: Type[T]) -> Type[T]:
        global_agent_registry.register(role, agent_class, **config)
        return agent_class
    return decorator


# 在模块末尾导入 time 避免循环导入
import time
