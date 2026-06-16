"""
工具系统 - 智能体的能力扩展
所有智能体可以调用这些工具来完成任务，不需要自己实现
"""
from __future__ import annotations

import abc
import asyncio
import logging
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Type, TypeVar, Callable
from enum import Enum, auto

logger = logging.getLogger(__name__)


class ToolStatus(Enum):
    """工具状态"""
    AVAILABLE = "available"
    UNAVAILABLE = "unavailable"
    ERROR = "error"
    RATE_LIMITED = "rate_limited"


@dataclass
class ToolResult:
    """工具执行结果"""
    success: bool
    result: Any = None
    error: str = ""
    execution_time: float = 0.0
    metadata: Dict[str, Any] = field(default_factory=dict)

    def __bool__(self) -> bool:
        return self.success

    def __str__(self) -> str:
        if self.success:
            return f"✅ ToolResult: {str(self.result)[:100]}"
        else:
            return f"❌ ToolResult: {self.error}"


class BaseTool(abc.ABC):
    """
    工具基类

    工具 vs 智能体：
    - 工具 = 单一功能、无状态、可复用
    - 智能体 = 完整流程、有状态、可以协作

    每个智能体可以使用多个工具
    """

    # 子类必须设置这些属性
    name: str = ""
    description: str = ""
    version: str = "1.0.0"

    # 可选配置
    timeout: int = 30
    max_retries: int = 2
    required_args: List[str] = field(default_factory=list)
    tags: List[str] = field(default_factory=list)

    def __init__(self):
        self.status = ToolStatus.AVAILABLE
        self.call_count = 0
        self.total_time = 0.0
        self.error_count = 0

    @abc.abstractmethod
    async def _run(self, **kwargs) -> Any:
        """实际的工具执行逻辑（子类必须实现）"""
        pass

    async def run(self, **kwargs) -> ToolResult:
        """
        工具执行入口（模板方法模式）
        包含：参数验证、重试、超时、统计
        """
        import time
        start_time = time.time()

        self.call_count += 1

        # 参数验证
        missing_args = [arg for arg in self.required_args if arg not in kwargs]
        if missing_args:
            self.error_count += 1
            return ToolResult(
                success=False,
                error=f"缺少必要参数: {missing_args}",
                execution_time=time.time() - start_time
            )

        # 带重试的执行
        for attempt in range(self.max_retries + 1):
            try:
                result = await asyncio.wait_for(
                    self._run(**kwargs),
                    timeout=self.timeout
                )

                elapsed = time.time() - start_time
                self.total_time += elapsed

                return ToolResult(
                    success=True,
                    result=result,
                    execution_time=elapsed
                )

            except asyncio.TimeoutError:
                if attempt < self.max_retries:
                    logger.warning(f"⏱️ 工具 {self.name} 超时，重试 {attempt + 1}/{self.max_retries}")
                    continue
                self.error_count += 1
                return ToolResult(
                    success=False,
                    error=f"工具执行超时（>{self.timeout}s）",
                    execution_time=time.time() - start_time
                )

            except Exception as e:
                if attempt < self.max_retries:
                    logger.warning(f"🔄 工具 {self.name} 出错重试: {e}")
                    continue
                self.error_count += 1
                return ToolResult(
                    success=False,
                    error=str(e),
                    execution_time=time.time() - start_time
                )

        # 所有重试都失败
        self.status = ToolStatus.ERROR
        return ToolResult(
            success=False,
            error=f"重试 {self.max_retries} 次后仍然失败",
            execution_time=time.time() - start_time
        )

    def get_stats(self) -> Dict[str, Any]:
        """获取工具调用统计"""
        avg_time = self.total_time / self.call_count if self.call_count > 0 else 0
        return {
            "name": self.name,
            "version": self.version,
            "call_count": self.call_count,
            "error_count": self.error_count,
            "success_rate": round(
                (self.call_count - self.error_count) / self.call_count,
                2
            ) if self.call_count > 0 else 1.0,
            "avg_execution_time": round(avg_time, 3),
            "status": self.status.value
        }

    def __str__(self) -> str:
        return f"{self.name} v{self.version}: {self.description}"


# ============================================
# 工具注册表
# ============================================

T = TypeVar('T', bound=BaseTool)


class ToolRegistry:
    """
    工具注册中心
    可以动态注册、查询、创建工具实例
    """

    def __init__(self):
        self._tools: Dict[str, Type[BaseTool]] = {}
        self._categories: Dict[str, List[str]] = {}

    def register(self, tool_class: Type[T], category: str = "general") -> None:
        """
        注册工具类

        Args:
            tool_class: 工具类（不是实例）
            category: 分类（方便管理）
        """
        if not issubclass(tool_class, BaseTool):
            raise ValueError(f"{tool_class} 必须继承自 BaseTool")

        if not tool_class.name:
            raise ValueError(f"工具类 {tool_class} 必须设置 name 属性")

        self._tools[tool_class.name] = tool_class

        if category not in self._categories:
            self._categories[category] = []
        self._categories[category].append(tool_class.name)

        logger.info(f"🔧 已注册工具: {tool_class.name} ({category})")

    def unregister(self, tool_name: str) -> None:
        """注销工具"""
        if tool_name in self._tools:
            del self._tools[tool_name]
            # 从分类中移除
            for tools in self._categories.values():
                if tool_name in tools:
                    tools.remove(tool_name)
            logger.info(f"♻️ 已注销工具: {tool_name}")

    def create(self, tool_name: str) -> Optional[BaseTool]:
        """创建工具实例"""
        tool_class = self._tools.get(tool_name)
        if tool_class:
            return tool_class()
        return None

    def get_available_tools(self, category: str = None) -> List[str]:
        """获取可用工具列表"""
        if category:
            return self._categories.get(category, []).copy()
        return list(self._tools.keys())

    def get_categories(self) -> List[str]:
        """获取所有工具分类"""
        return list(self._categories.keys())

    def get_tool_info(self, tool_name: str) -> Optional[Dict[str, Any]]:
        """获取工具详细信息"""
        tool_class = self._tools.get(tool_name)
        if tool_class:
            return {
                "name": tool_class.name,
                "description": tool_class.description,
                "version": tool_class.version,
                "timeout": tool_class.timeout,
                "max_retries": tool_class.max_retries,
                "required_args": tool_class.required_args,
                "tags": tool_class.tags
            }
        return None

    def __len__(self) -> int:
        return len(self._tools)

    def __contains__(self, tool_name: str) -> bool:
        return tool_name in self._tools


# 全局工具注册中心
global_tool_registry = ToolRegistry()


# 装饰器：便捷的工具注册方式
def register_tool(category: str = "general") -> Callable[[Type[T]], Type[T]]:
    """
    装饰器：注册工具类

    使用示例:
        @register_tool(category="file")
        class PdfExtractorTool(BaseTool):
            name = "pdf_extractor"
            description = "提取 PDF 文件内容和表格"
            pass
    """
    def decorator(tool_class: Type[T]) -> Type[T]:
        global_tool_registry.register(tool_class, category)
        return tool_class
    return decorator


# ============================================
# 工具上下文 - 给智能体提供便捷的工具访问
# ============================================

class ToolContext:
    """
    智能体的工具访问上下文
    提供便捷的工具调用方式，并自动管理工具实例
    """

    def __init__(self, registry: ToolRegistry = None):
        self.registry = registry or global_tool_registry
        self._instances: Dict[str, BaseTool] = {}
        self._call_history: List[Dict[str, Any]] = []

    async def call(self, tool_name: str, **kwargs) -> ToolResult:
        """调用工具"""
        if tool_name not in self._instances:
            tool = self.registry.create(tool_name)
            if not tool:
                return ToolResult(
                    success=False,
                    error=f"未知工具: {tool_name}，可用工具: {self.registry.get_available_tools()}"
                )
            self._instances[tool_name] = tool
        else:
            tool = self._instances[tool_name]

        result = await tool.run(**kwargs)

        # 记录调用历史
        self._call_history.append({
            "tool": tool_name,
            "success": result.success,
            "execution_time": result.execution_time,
            "timestamp": __import__("time").time()
        })

        return result

    def has_tool(self, tool_name: str) -> bool:
        """检查工具是否可用"""
        return tool_name in self.registry

    def list_tools(self, category: str = None) -> List[str]:
        """列出可用工具"""
        return self.registry.get_available_tools(category)

    def get_tool_stats(self, tool_name: str = None) -> Dict[str, Any]:
        """获取工具统计信息"""
        if tool_name:
            if tool_name in self._instances:
                return self._instances[tool_name].get_stats()
            return {}

        return {
            name: instance.get_stats()
            for name, instance in self._instances.items()
        }

    def get_call_history(self, limit: int = 100) -> List[Dict[str, Any]]:
        """获取调用历史"""
        return self._call_history[-limit:].copy()


# ============================================
# 便捷函数：直接调用工具
# ============================================

async def call_tool(tool_name: str, **kwargs) -> ToolResult:
    """便捷函数：直接调用一个工具"""
    context = ToolContext()
    return await context.call(tool_name, **kwargs)


def list_tools(category: str = None) -> List[str]:
    """便捷函数：列出所有可用工具"""
    return global_tool_registry.get_available_tools(category)


def get_tool_info(tool_name: str) -> Optional[Dict[str, Any]]:
    """便捷函数：获取工具信息"""
    return global_tool_registry.get_tool_info(tool_name)
