"""
Visualizer Agent - 可视化专家（深度优化版 v2.1）

负责优化图表，增强可视化效果，提供图表改进建议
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
    description = "优化可视化效果，提供专业图表建议"
    default_temperature = 0.3
    prompt_template = "visualizer_chart_optimization"

    def _register_capabilities(self) -> None:
        self.add_capability(AgentCapability(
            name="chart_assessment",
            description="评估图表质量和效果，包括美观性和信息传达效率",
            version="2.1.0"
        ))
        self.add_capability(AgentCapability(
            name="visual_advice",
            description="提供具体的可视化改进建议和代码建议",
            version="2.1.0"
        ))
        self.add_capability(AgentCapability(
            name="chart_type_recommendation",
            description="根据数据特点智能推荐最合适的图表类型",
            version="2.1.0"
        ))
        self.add_capability(AgentCapability(
            name="accessibility_audit",
            description="检查图表的可访问性和色盲友好性",
            version="2.1.0"
        ))

    async def execute(self, input_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        执行可视化评估和优化建议

        Args:
            input_data: 包含：
                - generated_files: 生成的文件列表
                - insights: 分析洞察
        """
        generated_files = input_data.get("generated_files", [])
        insights = self.context.get_shared("analysis_insights", {})

        # 筛选图片文件
        plot_files = [f for f in generated_files if f.endswith('.png')]

        # 评估现有图表质量
        chart_quality = self._assess_chart_quality(plot_files, insights)

        # 生成可视化建议
        visualization_advice = self._generate_advice(plot_files, insights)

        # 为报告准备图表引用说明
        chart_references = self._generate_chart_references(plot_files, insights)

        # 推荐补充图表类型
        additional_charts = self._recommend_additional_charts(insights, plot_files)

        # 保存到上下文
        self.context.set_shared("visualization_advice", visualization_advice)
        self.context.set_shared("chart_references", chart_references)

        return {
            "success": True,
            "summary": f"已评估 {len(plot_files)} 个图表，生成 {len(visualization_advice)} 条建议",
            "plot_count": len(plot_files),
            "plot_files": plot_files,
            "chart_quality_score": chart_quality["overall_score"],
            "visualization_advice": visualization_advice,
            "chart_references": chart_references,
            "recommended_additional_charts": additional_charts
        }

    def _assess_chart_quality(self, plot_files: List[str], insights: Dict) -> Dict[str, Any]:
        """评估图表质量分数"""
        if not plot_files:
            return {
                "overall_score": 0,
                "dimensions": {
                    "coverage": 0,
                    "diversity": 0,
                    "alignment": 0
                }
            }

        scores = {}

        # 1. 覆盖率：图表数量与关键发现数量的匹配度
        key_findings = len(insights.get("key_findings", []))
        if key_findings > 0:
            coverage_ratio = min(len(plot_files) / max(key_findings, 1), 1.0)
            scores["coverage"] = coverage_ratio * 30
        else:
            scores["coverage"] = 30 if len(plot_files) >= 2 else 15

        # 2. 多样性：图表类型多样性（通过文件名推断）
        chart_types = set()
        for f in plot_files:
            f_lower = f.lower()
            if any(kw in f_lower for kw in ["trend", "line", "趋势", "折线"]):
                chart_types.add("line")
            elif any(kw in f_lower for kw in ["bar", "柱状", "条形"]):
                chart_types.add("bar")
            elif any(kw in f_lower for kw in ["pie", "饼", "donut"]):
                chart_types.add("pie")
            elif any(kw in f_lower for kw in ["scatter", "散点"]):
                chart_types.add("scatter")
            elif any(kw in f_lower for kw in ["hist", "histogram", "分布"]):
                chart_types.add("histogram")
            elif any(kw in f_lower for kw in ["heatmap", "热力"]):
                chart_types.add("heatmap")
            else:
                chart_types.add("other")

        diversity_score = min(len(chart_types) * 10, 30)
        scores["diversity"] = diversity_score

        # 3. 洞察匹配度：图表是否支撑关键洞察
        scores["alignment"] = 30 if len(plot_files) >= max(1, len(insights.get("trends", []))) else 15

        # 4. 可访问性（基于最佳实践的保守估计）
        scores["accessibility"] = 10  # 默认假设 matplotlib 的默认配置有基本的可访问性

        overall_score = sum(scores.values())

        return {
            "overall_score": overall_score,
            "dimensions": scores,
            "chart_types_detected": list(chart_types)
        }

    def _generate_advice(self, plot_files: List[str], insights: Dict) -> List[Dict]:
        """生成可视化改进建议"""
        advice = []

        if not plot_files:
            advice.append({
                "priority": "high",
                "category": "coverage",
                "title": "缺少可视化图表",
                "description": "当前没有生成任何可视化图表，建议补充 2-3 个关键图表来直观展示分析结果",
                "actionable_suggestions": [
                    "为核心发现生成柱状对比图",
                    "为趋势分析生成折线图",
                    "为分布情况生成直方图或箱线图"
                ]
            })
        elif len(plot_files) < 3:
            advice.append({
                "priority": "medium",
                "category": "coverage",
                "title": "图表数量可以更丰富",
                "description": f"当前只有 {len(plot_files)} 个图表，可考虑补充更多角度的可视化",
                "actionable_suggestions": [
                    "考虑为每个关键发现配备对应的图表",
                    "增加相关性分析的可视化（散点图、热力图）"
                ]
            })

        # 根据洞察生成特定建议
        findings = insights.get("key_findings", [])
        trends = insights.get("trends", [])
        anomalies = insights.get("anomalies", [])

        if trends and not any("trend" in f.lower() or "趋势" in f for f in plot_files):
            advice.append({
                "priority": "high",
                "category": "trend_visualization",
                "title": "建议添加趋势可视化",
                "description": f"识别到 {len(trends)} 个重要趋势，建议用折线图直观展示变化过程",
                "actionable_suggestions": [
                    "生成时间序列折线图展示变化趋势",
                    "在图表上标注关键变化节点"
                ]
            })

        if anomalies and not any("anomaly" in f.lower() or "异常" in f for f in plot_files):
            advice.append({
                "priority": "medium",
                "category": "anomaly_highlight",
                "title": "建议在图表中突出异常点",
                "description": f"识别到 {len(anomalies)} 个异常点，建议在可视化中特别标注",
                "actionable_suggestions": [
                    "使用不同颜色或形状突出标记异常点",
                    "添加注释说明异常点的可能原因和业务影响"
                ]
            })

        # 通用最佳实践建议
        advice.extend([
            {
                "priority": "low",
                "category": "best_practice",
                "title": "图表优化建议",
                "description": "遵循数据可视化最佳实践，提升图表的专业性和可读性",
                "actionable_suggestions": [
                    "确保所有图表都有清晰的标题和坐标轴标签",
                    "使用一致的配色方案，保持图表间的视觉统一性",
                    "复杂图表可考虑添加注释说明关键信息点",
                    "考虑色盲友好的配色方案（避免红绿色组合）"
                ]
            }
        ])

        return advice

    def _generate_chart_references(self, plot_files: List[str], insights: Dict) -> List[Dict]:
        """生成图表引用说明（供报告使用）"""
        references = []

        key_findings = insights.get("key_findings", [])

        for i, plot_file in enumerate(plot_files[:10]):
            # 尝试将图表与洞察匹配
            matching_finding = None
            if i < len(key_findings):
                matching_finding = key_findings[i].get("finding", "")

            ref = {
                "id": f"chart_{i+1}",
                "file": plot_file,
                "title": f"图表 {i+1}: {self._infer_chart_title(plot_file)}",
                "description": matching_finding or f"展示分析结果的可视化图表 {i+1}",
                "recommended_location": "核心发现" if i == 0 else "趋势分析" if i == 1 else "附录"
            }
            references.append(ref)

        return references

    def _infer_chart_title(self, filename: str) -> str:
        """根据文件名推断图表标题"""
        filename_lower = filename.lower()

        if "trend" in filename_lower or "趋势" in filename_lower:
            return "趋势分析图"
        elif "bar" in filename_lower or "柱状" in filename_lower:
            return "对比分析柱状图"
        elif "pie" in filename_lower or "饼" in filename_lower:
            return "占比分布图"
        elif "dist" in filename_lower or "分布" in filename_lower:
            return "数据分布图"
        elif "corr" in filename_lower or "相关" in filename_lower:
            return "相关性分析图"
        else:
            return "数据可视化图表"

    def _recommend_additional_charts(self, insights: Dict, existing_plots: List[str]) -> List[Dict]:
        """基于洞察推荐应该补充的图表类型"""
        recommendations = []
        existing_types = set()

        # 检测已有图表类型
        for f in existing_plots:
            f_lower = f.lower()
            if any(kw in f_lower for kw in ["trend", "line", "趋势", "折线"]):
                existing_types.add("trend")
            elif any(kw in f_lower for kw in ["bar", "柱状", "条形", "对比"]):
                existing_types.add("comparison")
            elif any(kw in f_lower for kw in ["pie", "饼", "donut", "占比", "分布"]):
                existing_types.add("distribution")
            elif any(kw in f_lower for kw in ["scatter", "散点", "corr", "相关"]):
                existing_types.add("correlation")

        # 基于洞察内容推荐
        trends = insights.get("trends", [])
        if trends and "trend" not in existing_types:
            recommendations.append({
                "chart_type": "line_chart",
                "title": "趋势变化折线图",
                "purpose": "展示关键指标随时间的变化趋势",
                "priority": "high" if len(trends) >= 2 else "medium",
                "data_source": "时间序列数据"
            })

        findings = insights.get("key_findings", [])
        if findings and "comparison" not in existing_types:
            recommendations.append({
                "chart_type": "bar_chart",
                "title": "关键指标对比图",
                "purpose": "直观对比不同类别或维度的指标数值",
                "priority": "high",
                "data_source": "核心发现数据"
            })

        correlations = insights.get("correlations", [])
        if correlations and "correlation" not in existing_types:
            recommendations.append({
                "chart_type": "scatter_or_heatmap",
                "title": "相关性分析图",
                "purpose": "展示变量之间的相关关系",
                "priority": "medium",
                "data_source": "相关性分析数据"
            })

        return recommendations
