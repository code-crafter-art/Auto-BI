"""
工作流引擎 - 可配置、可扩展的智能体执行编排
支持：顺序执行、并行执行、条件分支、动态调整
"""
from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Callable, Set, Union
from enum import Enum, auto

from .message import AgentRole, Message, MessageType
from .context import AgentContext, ExecutionStatus
from .base import BaseAgent, global_agent_registry

logger = logging.getLogger(__name__)


class WorkflowType(Enum):
    """工作流类型"""
    SEQUENTIAL = "sequential"        # 顺序执行
    PARALLEL = "parallel"            # 并行执行
    CONDITIONAL = "conditional"      # 条件分支
    DYNAMIC = "dynamic"              # 动态规划（由 Planner 决定下一步）
    CHAIN_OF_THOUGHT = "cot"        # 思维链模式


class ExecutionStrategy(Enum):
    """执行策略"""
    STRICT = "strict"                # 任何步骤失败即终止
    CONTINUE_ON_ERROR = "continue"   # 某个步骤失败继续执行
    FALLBACK = "fallback"            # 失败后使用备选方案


@dataclass
class WorkflowStep:
    """工作流步骤定义"""
    step_id: str
    role: AgentRole
    description: str = ""
    enabled: bool = True

    # 执行控制
    depends_on: List[str] = field(default_factory=list)  # 依赖的步骤ID
    timeout: int = 120
    max_retries: int = 2

    # 条件执行（用于 CONDITIONAL 类型）
    condition: Optional[Callable[[AgentContext], bool]] = None

    # 数据映射（从前一步结果中提取参数）
    input_mapping: Dict[str, str] = field(default_factory=dict)  # 目标key: 源路径

    # 输出配置
    output_keys: List[str] = field(default_factory=list)  # 要保存到上下文的结果键

    # 回调
    on_start: Optional[Callable] = None
    on_complete: Optional[Callable] = None
    on_error: Optional[Callable] = None

    def __str__(self) -> str:
        return f"WorkflowStep({self.step_id}, {self.role.value})"


@dataclass
class WorkflowResult:
    """工作流执行结果"""
    success: bool
    workflow_id: str
    results: Dict[str, Dict[str, Any]]  # step_id -> 结果
    errors: List[str]
    execution_time: float
    completed_steps: int
    total_steps: int
    final_report: str = ""

    def __bool__(self) -> bool:
        return self.success

    def __str__(self) -> str:
        status = "✅" if self.success else "❌"
        return (
            f"{status} Workflow {self.workflow_id}: "
            f"{self.completed_steps}/{self.total_steps} steps completed, "
            f"time={self.execution_time:.2f}s"
        )


class WorkflowDefinition:
    """工作流定义 - 可以预定义各种分析场景的工作流"""

    def __init__(
        self,
        name: str,
        workflow_type: WorkflowType = WorkflowType.SEQUENTIAL,
        strategy: ExecutionStrategy = ExecutionStrategy.STRICT
    ):
        self.name = name
        self.workflow_type = workflow_type
        self.strategy = strategy
        self.steps: List[WorkflowStep] = []
        self.description = ""
        self.tags: Set[str] = set()

    def add_step(self, step: WorkflowStep) -> 'WorkflowDefinition':
        """添加步骤"""
        self.steps.append(step)
        return self

    def add_steps(self, steps: List[WorkflowStep]) -> 'WorkflowDefinition':
        """批量添加步骤"""
        self.steps.extend(steps)
        return self

    def get_step(self, step_id: str) -> Optional[WorkflowStep]:
        """根据ID获取步骤"""
        for step in self.steps:
            if step.step_id == step_id:
                return step
        return None

    def validate(self) -> bool:
        """验证工作流定义的正确性"""
        # 检查重复的 step_id
        step_ids = [s.step_id for s in self.steps]
        if len(step_ids) != len(set(step_ids)):
            logger.error(f"工作流 {self.name} 有重复的 step_id")
            return False

        # 检查依赖是否存在
        for step in self.steps:
            for dep in step.depends_on:
                if dep not in step_ids:
                    logger.error(f"步骤 {step.step_id} 依赖不存在的步骤 {dep}")
                    return False

        # 检查所有角色是否已注册
        for step in self.steps:
            if not global_agent_registry.is_registered(step.role):
                logger.error(f"步骤 {step.step_id} 使用了未注册的角色 {step.role}")
                return False

        return True

    def __len__(self) -> int:
        return len(self.steps)


# ============================================
# 预定义工作流模板
# ============================================

class WorkflowTemplates:
    """预定义的工作流模板库"""

    @staticmethod
    def basic_analysis() -> WorkflowDefinition:
        """
        基础数据分析工作流
        规划 → 代码生成 → 代码审查 → 执行分析 → 报告生成
        """
        wf = WorkflowDefinition("basic_analysis", WorkflowType.SEQUENTIAL)
        wf.description = "标准的单文件数据分析流程"
        wf.add_steps([
            WorkflowStep(
                step_id="plan",
                role=AgentRole.PLANNER,
                description="分析需求，制定执行计划"
            ),
            WorkflowStep(
                step_id="code",
                role=AgentRole.CODER,
                description="生成分析代码",
                depends_on=["plan"]
            ),
            WorkflowStep(
                step_id="review",
                role=AgentRole.REVIEWER,
                description="审查并优化代码",
                depends_on=["code"]
            ),
            WorkflowStep(
                step_id="analyze",
                role=AgentRole.ANALYST,
                description="执行分析，提取洞察",
                depends_on=["review"]
            ),
            WorkflowStep(
                step_id="report",
                role=AgentRole.REPORTER,
                description="生成最终报告",
                depends_on=["analyze"]
            ),
        ])
        return wf

    @staticmethod
    def full_analysis() -> WorkflowDefinition:
        """
        完整数据分析工作流（含数据检索和可视化）
        """
        wf = WorkflowDefinition("full_analysis", WorkflowType.SEQUENTIAL)
        wf.description = "完整的数据分析流程，包含网络检索和可视化优化"
        wf.add_steps([
            WorkflowStep(
                step_id="research",
                role=AgentRole.RESEARCHER,
                description="搜索并下载相关数据文件"
            ),
            WorkflowStep(
                step_id="plan",
                role=AgentRole.PLANNER,
                description="分析需求，制定执行计划",
                depends_on=["research"]
            ),
            WorkflowStep(
                step_id="code",
                role=AgentRole.CODER,
                description="生成分析代码",
                depends_on=["plan"]
            ),
            WorkflowStep(
                step_id="review",
                role=AgentRole.REVIEWER,
                description="审查并优化代码",
                depends_on=["code"]
            ),
            WorkflowStep(
                step_id="analyze",
                role=AgentRole.ANALYST,
                description="执行分析，提取洞察",
                depends_on=["review"]
            ),
            WorkflowStep(
                step_id="visualize",
                role=AgentRole.VISUALIZER,
                description="优化可视化结果",
                depends_on=["analyze"]
            ),
            WorkflowStep(
                step_id="report",
                role=AgentRole.REPORTER,
                description="生成最终报告",
                depends_on=["visualize"]
            ),
        ])
        return wf

    @staticmethod
    def multi_file_analysis() -> WorkflowDefinition:
        """
        多文件对比分析工作流
        """
        wf = WorkflowDefinition("multi_file_analysis", WorkflowType.PARALLEL)
        wf.description = "多文件并行处理，最后汇总对比"
        wf.add_steps([
            WorkflowStep(
                step_id="plan",
                role=AgentRole.PLANNER,
                description="分析多文件对比策略"
            ),
            # file_1, file_2... 等步骤会在运行时动态添加
            WorkflowStep(
                step_id="synthesize",
                role=AgentRole.ANALYST,
                description="综合所有文件分析结果"
            ),
            WorkflowStep(
                step_id="report",
                role=AgentRole.REPORTER,
                description="生成对比报告",
                depends_on=["synthesize"]
            ),
        ])
        return wf

    @staticmethod
    def research_only() -> WorkflowDefinition:
        """
        仅进行数据检索和下载
        """
        wf = WorkflowDefinition("research_only", WorkflowType.SEQUENTIAL)
        wf.description = "搜索并下载数据文件，不进行分析"
        wf.add_steps([
            WorkflowStep(
                step_id="research",
                role=AgentRole.RESEARCHER,
                description="搜索并下载相关数据文件"
            ),
        ])
        return wf

    @staticmethod
    def dynamic() -> WorkflowDefinition:
        """
        动态工作流 - 每一步由 Planner 决定下一步做什么
        最灵活，但也最消耗 tokens
        """
        wf = WorkflowDefinition("dynamic", WorkflowType.DYNAMIC)
        wf.description = "动态规划工作流，每一步由 Planner 决定"
        # 只有一个初始步骤，后续步骤由 Planner 动态决定
        wf.add_step(WorkflowStep(
            step_id="plan",
            role=AgentRole.PLANNER,
            description="初始规划，决定后续步骤"
        ))
        return wf


# ============================================
# 工作流执行引擎
# ============================================

class WorkflowEngine:
    """
    工作流执行引擎

    负责：
    1. 解析工作流定义
    2. 管理执行顺序（依赖解析）
    3. 创建和调度智能体
    4. 错误处理和重试
    5. 状态回调通知
    """

    def __init__(
        self,
        context: AgentContext,
        status_callback: Optional[Callable[[str, str], None]] = None
    ):
        self.context = context
        self.status_callback = status_callback or (lambda msg, detail: None)
        self.step_results: Dict[str, Dict[str, Any]] = {}

    async def execute(
        self,
        workflow: WorkflowDefinition,
        initial_input: Dict[str, Any]
    ) -> WorkflowResult:
        """
        执行工作流

        Args:
            workflow: 工作流定义
            initial_input: 初始输入数据

        Returns:
            工作流执行结果
        """
        import time
        start_time = time.time()
        errors: List[str] = []

        self.status_callback("workflow_start", f"开始执行工作流: {workflow.name}")
        logger.info(f"🚀 开始执行工作流 '{workflow.name}'，共 {len(workflow.steps)} 个步骤")

        # 验证工作流
        if not workflow.validate():
            error_msg = f"工作流 {workflow.name} 验证失败"
            logger.error(error_msg)
            return WorkflowResult(
                success=False,
                workflow_id=self.context.workflow_id,
                results={},
                errors=[error_msg],
                execution_time=time.time() - start_time,
                completed_steps=0,
                total_steps=len(workflow.steps)
            )

        completed_count = 0

        # 根据工作流类型选择执行方式
        try:
            if workflow.workflow_type == WorkflowType.SEQUENTIAL:
                completed_count, errors = await self._execute_sequential(
                    workflow.steps,
                    initial_input
                )
            elif workflow.workflow_type == WorkflowType.PARALLEL:
                completed_count, errors = await self._execute_parallel(
                    workflow.steps,
                    initial_input
                )
            elif workflow.workflow_type == WorkflowType.DYNAMIC:
                completed_count, errors = await self._execute_dynamic(
                    workflow.steps,
                    initial_input
                )
            else:
                errors = [f"不支持的工作流类型: {workflow.workflow_type}"]

        except Exception as e:
            logger.error(f"工作流执行异常: {e}", exc_info=True)
            errors.append(str(e))

        # 获取最终报告
        final_report = self.step_results.get(
            "report",
            {}
        ).get("result", {}).get("report", "分析完成")

        success = len(errors) == 0 and completed_count == len(workflow.steps)

        result = WorkflowResult(
            success=success,
            workflow_id=self.context.workflow_id,
            results=self.step_results.copy(),
            errors=errors,
            execution_time=time.time() - start_time,
            completed_steps=completed_count,
            total_steps=len(workflow.steps),
            final_report=final_report
        )

        self.status_callback(
            "workflow_complete",
            f"工作流 {'成功' if success else '失败'}，"
            f"{completed_count}/{len(workflow.steps)} 步骤完成，"
            f"耗时 {result.execution_time:.2f}s"
        )

        logger.info(f"🏁 工作流完成: {result}")
        return result

    async def _execute_sequential(
        self,
        steps: List[WorkflowStep],
        initial_input: Dict[str, Any]
    ) -> tuple[int, List[str]]:
        """顺序执行工作流"""
        completed_count = 0
        errors: List[str] = []
        input_data = initial_input

        for step in steps:
            if not step.enabled:
                logger.info(f"⏭️  跳过禁用的步骤: {step.step_id}")
                continue

            # 检查依赖
            if not self._check_dependencies(step):
                error_msg = f"步骤 {step.step_id} 依赖未满足: {step.depends_on}"
                logger.error(error_msg)
                errors.append(error_msg)
                continue

            # 检查条件
            if step.condition and not step.condition(self.context):
                logger.info(f"⏭️  跳过不满足条件的步骤: {step.step_id}")
                continue

            # 执行步骤
            success, error = await self._execute_step(step, input_data)

            if success:
                completed_count += 1
                # 使用上一步结果作为下一步输入
                step_result = self.step_results.get(step.step_id, {})
                input_data = {**input_data, **step_result}
            elif error:
                errors.append(error)
                break  # 顺序执行遇到错误终止

        return completed_count, errors

    async def _execute_parallel(
        self,
        steps: List[WorkflowStep],
        initial_input: Dict[str, Any]
    ) -> tuple[int, List[str]]:
        """并行执行工作流（无依赖的步骤同时执行）"""
        completed_count = 0
        errors: List[str] = []

        # 按依赖关系分组，同一层级的并行执行
        execution_groups = self._group_by_dependencies(steps)

        for group in execution_groups:
            enabled_steps = [s for s in group if s.enabled]
            if not enabled_steps:
                continue

            # 并行执行这一组
            tasks = [
                self._execute_step(step, initial_input)
                for step in enabled_steps
            ]
            results = await asyncio.gather(*tasks, return_exceptions=True)

            for step, (success, error) in zip(enabled_steps, results):
                if success:
                    completed_count += 1
                elif error:
                    errors.append(error)

        return completed_count, errors

    async def _execute_dynamic(
        self,
        initial_steps: List[WorkflowStep],
        initial_input: Dict[str, Any]
    ) -> tuple[int, List[str]]:
        """动态工作流 - 由 Planner 决定每一步做什么"""
        completed_count = 0
        errors: List[str] = []
        max_steps = 10  # 防止无限循环
        current_step_id = 0

        while current_step_id < max_steps:
            # 调用 Planner 决定下一步做什么
            planner = global_agent_registry.create(
                AgentRole.PLANNER,
                self.context
            )

            planner_input = {
                "previous_results": self.step_results,
                "query": initial_input.get("query", ""),
                "current_step": current_step_id
            }

            planner_result = await planner.run(planner_input)

            if not planner_result.get("success"):
                errors.append(f"Planner 执行失败: {planner_result.get('error')}")
                break

            # 检查是否完成
            if planner_result.get("is_complete", False):
                logger.info("Planner 决定工作流完成")
                break

            # 提取 Planner 决定的下一步
            next_role = planner_result.get("next_role")
            if not next_role:
                errors.append("Planner 没有指定下一步角色")
                break

            # 动态创建并执行步骤
            step = WorkflowStep(
                step_id=f"dynamic_{current_step_id}",
                role=AgentRole(next_role),
                description=planner_result.get("next_description", "动态步骤")
            )

            success, error = await self._execute_step(
                step,
                {**initial_input, **planner_result.get("next_input", {})}
            )

            if success:
                completed_count += 1
            elif error:
                errors.append(error)
                break

            current_step_id += 1

        return completed_count, errors

    async def _execute_step(
        self,
        step: WorkflowStep,
        input_data: Dict[str, Any]
    ) -> tuple[bool, Optional[str]]:
        """执行单个步骤"""
        self.status_callback(f"step_{step.step_id}_start", step.description)
        logger.info(f"📍 执行步骤: {step.step_id} ({step.role.value})")

        try:
            # 创建智能体
            agent = global_agent_registry.create(step.role, self.context)
            agent.timeout_seconds = step.timeout
            agent.max_retries = step.max_retries

            # 应用输入映射
            mapped_input = self._apply_input_mapping(input_data, step)

            # 前置回调
            if step.on_start:
                step.on_start(step, mapped_input)

            # 执行
            result = await agent.run(mapped_input)

            # 保存结果到上下文
            self.step_results[step.step_id] = result

            # 保存指定的输出键到全局上下文
            for key in step.output_keys:
                if key in result:
                    self.context.set_shared(key, result[key])

            # 后置回调
            if step.on_complete:
                step.on_complete(step, result)

            self.status_callback(f"step_{step.step_id}_complete", f"{step.description} 完成")
            return True, None

        except Exception as e:
            logger.error(f"步骤 {step.step_id} 执行失败: {e}", exc_info=True)
            if step.on_error:
                step.on_error(step, e)
            self.status_callback(f"step_{step.step_id}_error", str(e))
            return False, str(e)

    def _check_dependencies(self, step: WorkflowStep) -> bool:
        """检查步骤的依赖是否都已完成"""
        for dep in step.depends_on:
            dep_result = self.step_results.get(dep, {})
            if not dep_result.get("success", False):
                return False
        return True

    def _apply_input_mapping(
        self,
        input_data: Dict[str, Any],
        step: WorkflowStep
    ) -> Dict[str, Any]:
        """应用输入映射，从之前的结果中提取数据"""
        result = input_data.copy()

        for target_key, source_path in step.input_mapping.items():
            # 支持简单的点号路径语法："step1.result.data"
            parts = source_path.split(".")
            value = self.step_results

            for part in parts:
                if isinstance(value, dict) and part in value:
                    value = value[part]
                else:
                    value = None
                    break

            if value is not None:
                result[target_key] = value

        return result

    def _group_by_dependencies(
        self,
        steps: List[WorkflowStep]
    ) -> List[List[WorkflowStep]]:
        """按依赖关系分组，用于并行执行"""
        # 简单的拓扑排序实现
        completed = set()
        groups = []

        while len(completed) < len(steps):
            current_group = []

            for step in steps:
                if step.step_id in completed:
                    continue

                # 检查所有依赖是否已完成
                deps_complete = all(dep in completed for dep in step.depends_on)
                if deps_complete:
                    current_group.append(step)

            if not current_group:
                # 应该不会发生，因为前面已经验证过了
                break

            groups.append(current_group)
            completed.update(s.step_id for s in current_group)

        return groups
