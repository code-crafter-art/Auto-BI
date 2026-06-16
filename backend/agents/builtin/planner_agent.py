"""
Planner Agent - 任务规划师
负责理解用户需求，分解任务，制定详细的执行计划
"""
import json
from typing import Dict, Any, List

from agents.core import (
    BaseAgent,
    AgentRole,
    AgentCapability,
    register_agent
)


@register_agent(AgentRole.PLANNER)
class PlannerAgent(BaseAgent):
    """
    任务规划师

    职责：
    - 理解用户分析需求
    - 判断是否需要外部数据检索
    - 分解任务为可执行步骤
    - 指定各阶段的智能体角色
    - 设定分析的重点方向
    """

    role = AgentRole.PLANNER
    description = "分析需求，制定执行计划"
    max_retries = 2

    def _register_capabilities(self) -> None:
        """注册规划师的能力"""
        self.add_capability(AgentCapability(
            name="requirement_analysis",
            description="分析用户需求的复杂度和类型",
            tags=["planning", "analysis"]
        ))
        self.add_capability(AgentCapability(
            name="task_decomposition",
            description="将复杂任务分解为可执行的子步骤",
            tags=["planning", "decomposition"]
        ))
        self.add_capability(AgentCapability(
            name="file_type_detection",
            description="判断需要哪些类型的数据文件",
            tags=["data", "files"]
        ))

    async def execute(self, input_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        执行规划

        Args:
            input_data: 包含以下字段：
                - query: 用户原始查询
                - selected_files: 已上传的文件列表
                - file_context: 文件上下文（如有）
                - mode: 分析模式
                - output_type: 输出类型

        Returns:
            规划结果字典
        """
        query = input_data.get("query", "")
        selected_files = input_data.get("selected_files", [])
        mode = input_data.get("mode", "analysis")
        output_type = input_data.get("output_type", "auto")

        system_prompt = f"""你是一位资深数据科学项目经理。请分析用户的数据分析需求，制定清晰的执行计划。

请输出 JSON 格式的规划结果：
{{
    "task_summary": "用一两句话总结任务目标",
    "requires_online_search": true/false,
    "search_keywords": ["关键词1", "关键词2"],
    "preferred_file_types": ["csv", "pdf", "xlsx"],
    "analysis_focus": ["重点1", "重点2", "重点3"],
    "visualization_hints": ["图表类型建议1", "建议2"],
    "estimated_complexity": "simple/medium/high",
    "success_criteria": ["成功标准1", "成功标准2"]
}}

判断规则：
- requires_online_search: 用户要求"搜索"、"最新数据"、"年报"、"财报"等，或没有上传文件时为 true
- analysis_focus: 从查询中提取的分析重点，如趋势分析、对比分析、异常检测等
- visualization_hints: 适合的图表类型建议
"""

        file_info = f"\n已上传文件: {selected_files}" if selected_files else "\n用户未上传文件"
        user_prompt = f"用户需求: {query}\n工作模式: {mode}\n输出目标: {output_type}{file_info}\n\n请给出详细的任务规划。"

        try:
            response = self._llm_invoke(system_prompt, user_prompt, json_mode=True)
            plan = json.loads(response)
        except (json.JSONDecodeError, Exception) as e:
            # 兜底方案：生成保守的默认计划
            plan = {
                "task_summary": query,
                "requires_online_search": len(selected_files) == 0 or "搜索" in query,
                "search_keywords": [query],
                "preferred_file_types": ["csv", "pdf", "xlsx"],
                "analysis_focus": ["数据概览", "关键指标", "可视化展示"],
                "visualization_hints": ["柱状图", "折线图", "饼图"],
                "estimated_complexity": "medium",
                "success_criteria": ["代码执行成功", "生成可视化图表", "给出有价值的洞察"]
            }
            plan["_error"] = str(e)

        # 保存计划到共享上下文
        self.context.set_shared("execution_plan", plan)
        self.context.set_shared("analysis_focus", plan.get("analysis_focus", []))

        return {
            "success": True,
            "summary": f"规划完成，复杂度: {plan.get('estimated_complexity', 'medium')}",
            "plan": plan,
            "needs_research": plan.get("requires_online_search", False),
            "next_role": self._determine_next_role(plan, selected_files)
        }

    def _determine_next_role(self, plan: Dict, selected_files: List[str]) -> str:
        """决定下一个执行的角色"""
        if plan.get("requires_online_search", False) and not selected_files:
            return AgentRole.RESEARCHER.value
        return AgentRole.CODER.value
