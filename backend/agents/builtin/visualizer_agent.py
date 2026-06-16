"""
Visualizer Agent - 可视化专家
负责优化图表，增强可视化效果
"""
from typing import Dict, Any, List

from agents.core import (
    BaseAgent,
    AgentRole,
    AgentCapability,
    register_agent
)


@register_agent(AgentRole.VISUALIZER)
class VisualizerAgent(BaseAgent):
    """
    可视化专家

    职责：
    - 评估已生成图表的质量
    - 建议优化方向
    - 生成可视化增强代码（可选）
    - 为报告准备图表引用说明
    """

    role = AgentRole.VISUALIZER
    description = "优化可视化效果"

    def _register_capabilities(self) -> None:
        self.add_capability(AgentCapability(
            name="chart_assessment",
            description="评估图表质量和效果"
        ))
        self.add_capability(AgentCapability(
            name="visual_advice",
            description="提供可视化改进建议"
        ))

    async def execute(self, input_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        执行可视化评估和优化建议

        Args:
            input_data: 包含：
                - generated_files: 生成的文件列表
                - insights: 分析洞察

        Returns:
            可视化评估结果和建议
        """
        generated_files = input_data.get("generated_files", [])
        insights = input_data.get("insights", {})

        # 筛选图片文件
        plot_files = [f for f in generated_files if f.endswith('.png')]

        # 生成可视化建议
        visualization_advice = self._generate_advice(plot_files, insights)

        # 为报告准备图表引用说明
        chart_references = []
        for i, plot_file in enumerate(plot_files[:5]):
            chart_references.append({
                "file": plot_file,
                "reference_id": f"图{i+1}",
                "caption": f"可视化图表 {i+1}"
            })

        # 保存到上下文
        self.context.set_shared("visualization_advice", visualization_advice)
        self.context.set_shared("chart_references", chart_references)

        return {
            "success": True,
            "summary": f"已评估 {len(plot_files)} 个图表，生成 {len(visualization_advice)} 条建议",
            "plot_count": len(plot_files),
            "plot_files": plot_files,
            "visualization_advice": visualization_advice,
            "chart_references": chart_references
        }

    def _generate_advice(
        self,
        plot_files: List[str],
        insights: Dict
    ) -> List[str]:
        """生成可视化改进建议"""
        advice = []

        if not plot_files:
            advice.append("没有生成可视化图表，建议补充 1-3 个关键图表")
        elif len(plot_files) < 3:
            advice.append(f"当前有 {len(plot_files)} 个图表，可考虑补充更多角度的可视化")

        # 根据洞察生成特定建议
        findings = insights.get("key_findings", [])
        if findings and len(plot_files) < len(findings):
            advice.append(f"有 {len(findings)} 个关键发现，建议为每个重要发现都配备对应的图表")

        # 默认建议
        advice.extend([
            "确保所有图表都有清晰的标题和坐标轴标签",
            "注意配色方案的一致性和可读性",
            "复杂图表可考虑添加注释说明关键信息点"
        ])

        return advice
