"""
智能体基类 - 深度优化版
集成：指标收集、提示词模板、统一 JSON 处理、上下文裁剪
"""
from __future__ import annotations

import abc
import asyncio
import json
import logging
import time
from typing import Any, Dict, List, Optional, Type, TypeVar, Callable
from dataclasses import dataclass, field

from .message import Message, AgentRole, MessageType, create_result_message
from .context import AgentContext, ExecutionStatus

# 新基础设施导入
from ..llm_setup import llm_invoke
from .metrics import metrics, record_agent_execution, timed
from .prompt_templates import get_template, render_prompt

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


class JSONParseError(ValueError):
    """JSON 解析失败异常"""
    pass


class BaseAgent(abc.ABC):
    """
    智能体抽象基类 - 深度优化版

    设计原则：
    1. 单一职责：每个智能体只做一件事，做到最好
    2. 标准接口：所有智能体遵循相同的执行协议
    3. 可观测：所有操作都可追踪、可审计
    4. 可重试：内置错误处理和重试机制
    5. 可扩展：支持动态添加能力和工具
    6. 高质量：统一 LLM 调用、JSON 处理、错误处理
    """

    # 类级别配置（子类可以覆盖）
    role: AgentRole
    description: str = ""
    max_retries: int = 3
    timeout_seconds: int = 120

    # LLM 配置
    default_temperature: float = 0.1
    use_llm_cache: bool = True
    llm_cache_ttl: int = 3600  # 1 小时

    # 提示词模板名称（子类指定）
    prompt_template: Optional[str] = None

    def __init__(self, context: AgentContext):
        self.context = context
        self.capabilities: List[AgentCapability] = []
        self.tools: Dict[str, Callable] = {}
        self.step_id: Optional[str] = None

        # 性能统计
        self.execution_count = 0
        self.total_execution_time = 0.0
        self.llm_call_count = 0
        self.total_llm_time = 0.0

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
        start_time = time.time()

        try:
            # 1. 开始执行步骤
            self.step_id = self.context.start_step(self.role, self.description)
            logger.info(f"🚀 [{self.role.value}] 开始执行: {self.description}")

            # 记录开始指标
            metrics.inc("agent_starts_total", role=self.role.value)

            # 2. 前置钩子
            await self.before_execute(input_data)

            # 3. 核心执行（带超时保护 + 指标收集）
            with metrics.timeit("agent_execution_duration_seconds", role=self.role.value):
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

            # 记录成功指标
            elapsed = time.time() - start_time
            self.total_execution_time += elapsed
            record_agent_execution(self.role.value, elapsed, success=True)

            logger.info(f"✅ [{self.role.value}] 执行成功，耗时: {elapsed:.2f}s")
            return result

        except asyncio.TimeoutError:
            error_msg = f"执行超时（>{self.timeout_seconds}s）"
            return await self._handle_error(input_data, TimeoutError(error_msg))

        except Exception as e:
            logger.error(f"❌ [{self.role.value}] 执行失败: {e}", exc_info=True)
            return await self._handle_error(input_data, e)

        finally:
            pass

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
    # LLM 调用封装（统一处理重试、缓存、指标）
    # ============================================

    def _llm_invoke(
        self,
        system_prompt: str,
        user_prompt: str,
        temperature: Optional[float] = None,
        json_mode: bool = False,
        use_cache: Optional[bool] = None,
        max_retries: int = 3,
    ) -> str:
        """
        调用 LLM 的便捷方法 - 增强版

        Args:
            system_prompt: 系统提示词
            user_prompt: 用户提示词
            temperature: 温度参数
            json_mode: 是否需要 JSON 输出（会自动清理）
            use_cache: 是否使用缓存（默认使用类配置）
            max_retries: JSON 解析失败时的重试次数

        Returns:
            LLM 响应内容
        """
        start_time = time.time()
        self.llm_call_count += 1

        if use_cache is None:
            use_cache = self.use_llm_cache

        if temperature is None:
            temperature = self.default_temperature

        last_error = None
        for attempt in range(max_retries):
            try:
                content = llm_invoke(
                    system_prompt=system_prompt,
                    user_prompt=user_prompt,
                    temperature=temperature,
                    use_cache=use_cache,
                    cache_ttl=self.llm_cache_ttl,
                    json_mode=json_mode,
                )

                # JSON 模式下尝试解析验证
                if json_mode:
                    _ = json.loads(content)

                llm_time = time.time() - start_time
                self.total_llm_time += llm_time
                return content

            except json.JSONDecodeError as e:
                last_error = e
                logger.warning(
                    f"🔄 JSON 解析失败，重试 {attempt + 1}/{max_retries}: {e}"
                )
                # 可以在这里加入错误反馈给 LLM 重新生成
                if attempt < max_retries - 1:
                    user_prompt += f"\n\n注意：之前的输出 JSON 解析失败: {e}。请输出严格的 JSON 格式。"
                continue

            except Exception as e:
                last_error = e
                logger.error(f"❌ LLM 调用失败: {e}")
                raise

        # 所有重试都失败
        raise JSONParseError(f"JSON 解析重试 {max_retries} 次后仍失败: {last_error}")

    def _llm_invoke_json(
        self,
        system_prompt: str,
        user_prompt: str,
        temperature: Optional[float] = None,
        max_retries: int = 3,
    ) -> Dict[str, Any]:
        """
        调用 LLM 并解析为 JSON 对象

        Args:
            system_prompt: 系统提示词
            user_prompt: 用户提示词
            temperature: 温度参数
            max_retries: 最大重试次数

        Returns:
            解析后的 JSON 对象
        """
        content = self._llm_invoke(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            temperature=temperature,
            json_mode=True,
            max_retries=max_retries,
        )
        return json.loads(content)

    def _render_prompt(self, **kwargs) -> tuple[str, str]:
        """
        使用提示词模板渲染系统和用户提示词

        子类需要设置 self.prompt_template 或重写此方法
        """
        if not self.prompt_template:
            raise ValueError(f"智能体 {self.role} 未设置 prompt_template")

        return render_prompt(self.prompt_template, **kwargs)

    # ============================================
    # 上下文裁剪 - 避免 Token 超限
    # ============================================

    def _truncate_text(self, text: str, max_chars: int = 3000, from_end: bool = False) -> str:
        """
        智能裁剪文本，保留关键信息

        Args:
            text: 原始文本
            max_chars: 最大字符数
            from_end: 是否从末尾开始保留（True 保留尾部，False 保留头部）

        Returns:
            裁剪后的文本
        """
        if not text or len(text) <= max_chars:
            return text

        truncated = f"... [已裁剪，原长度 {len(text)} 字符] ..."

        if from_end:
            return text[-max_chars:] + truncated
        else:
            return text[:max_chars] + truncated

    def _smart_truncate(
        self,
        text: str,
        max_chars: int = 5000,
        keep_lines: Optional[int] = None,
        keep_columns: bool = True,
    ) -> str:
        """
        智能裁剪 - 针对表格/CSV 输出等结构化文本

        Args:
            text: 原始文本
            max_chars: 最大字符数
            keep_lines: 保留的行数（None 表示根据字符数自动决定）
            keep_columns: 是否保留表头（第一行）

        Returns:
            裁剪后的文本
        """
        if len(text) <= max_chars:
            return text

        lines = text.split('\n')

        if keep_lines is None:
            # 估算行数
            avg_line_length = len(text) / len(lines) if lines else 100
            keep_lines = int(max_chars / avg_line_length)

        if keep_columns and len(lines) > 1:
            # 保留表头 + 前 N 行
            header = lines[0]
            kept = lines[1:keep_lines]
            result = [header] + kept
            result.append(f"\n... [裁剪了 {len(lines) - keep_lines} 行，共 {len(lines)} 行] ...")
            return '\n'.join(result)
        else:
            # 直接保留前 N 行
            kept = lines[:keep_lines]
            kept.append(f"\n... [裁剪了 {len(lines) - keep_lines} 行] ...")
            return '\n'.join(kept)

    # ============================================
    # 内部方法
    # ============================================

    async def _handle_error(self, input_data: Dict[str, Any], error: Exception) -> Dict[str, Any]:
        """统一错误处理"""
        # 调用错误钩子
        await self.on_error(error, input_data)

        # 记录错误
        error_count = self.context.record_error(self.role)

        # 记录错误指标
        record_agent_execution(self.role.value, 0, success=False)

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
        avg_llm_time = (
            self.total_llm_time / self.llm_call_count
            if self.llm_call_count > 0
            else 0.0
        )
        return {
            "role": self.role.value,
            "execution_count": self.execution_count,
            "total_execution_time": round(self.total_execution_time, 2),
            "avg_execution_time": round(avg_time, 2),
            "llm_call_count": self.llm_call_count,
            "avg_llm_time_ms": round(avg_llm_time * 1000, 1),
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
        if 'temperature' in config:
            agent.default_temperature = config['temperature']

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
