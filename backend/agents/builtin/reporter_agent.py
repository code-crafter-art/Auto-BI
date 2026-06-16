"""
Reporter Agent - 报告官
负责整合所有智能体的输出，生成高质量的最终报告
"""
from typing import Dict, Any, List

from agents.core import (
    BaseAgent,
    AgentRole,
    AgentCapability,
    register_agent
)


@register_agent(AgentRole.REPORTER)
class ReporterAgent(BaseAgent):
    """
    报告官

    职责：
    - 整合所有分析阶段的结果
    - 生成结构清晰、专业的分析报告
    - 确保报告格式美观
    - 突出关键洞察和建议
    """

    role = AgentRole.REPORTER
    description = "整合结果，生成最终分析报告"

    def _register_capabilities(self) -> None:
        self.add_capability(AgentCapability(
            name="report_synthesis",
            description="整合多源信息生成综合报告"
        ))
        self.add_capability(AgentCapability(
            name="visual_narrative",
            description="将数据和洞察转化为叙事"
        ))

    async def execute(self, input_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        生成最终报告

        Args:
            input_data: 包含：
                - query: 用户原始查询
                - execution_result: 执行结果
                - generated_files: 生成的文件列表
                - downloaded_files: 下载的文件列表
                - analysis_insights: 分析洞察（可选）

        Returns:
            最终报告
        """
        query = input_data.get("query", "")
        execution_result = input_data.get("execution_result", {})
        generated_files = input_data.get("generated_files", [])
        downloaded_files = input_data.get("downloaded_files", [])
        insights = self.context.get_shared("analysis_insights", {})

        system_prompt = """你是一位专业的商业智能报告撰写专家。
请基于分析结果，生成一份高质量的中文分析报告。

报告结构：

# 📊 数据分析报告

## 📋 任务概述
- 分析目标
- 数据来源

## 🔍 数据概览
- 数据基本情况
- 质量评估

## 🎯 核心发现
（突出最关键的 3-5 个发现，每个发现配数据支撑）

## 📈 趋势分析
- 增长/下降/周期性趋势

## ⚠️  异常与警示
- 数据中的异常点
- 需要注意的问题

## 💡 业务建议
- 可执行的建议
- 下一步行动方向

## 📎 附录
- 生成的文件列表

要求：
1. 语言专业、精炼、有洞察力
2. 使用 Emoji 增强可读性和美观度
3. 每个结论都要有数据支撑
4. 给出具体、可执行的建议
5. 使用 Markdown 格式

请直接输出报告内容，不要有多余的说明。"""

        stdout = execution_result.get("stdout", "")
        context_parts = [
            f"分析任务：{query}",
            f"下载的文件：{downloaded_files}",
            f"生成的文件：{generated_files}",
            f"代码执行输出：\n{stdout[:2000]}",
        ]

        if insights:
            context_parts.append(f"分析洞察：{str(insights)[:1500]}")

        user_prompt = "\n\n".join(context_parts) + "\n\n请生成最终分析报告。"

        report = self._llm_invoke(system_prompt, user_prompt)

        # 保存报告到上下文
        self.context.set_shared("final_report", report)

        return {
            "success": True,
            "summary": "报告生成完成",
            "report": report,
            "report_length": len(report),
            "generated_files": generated_files,
            "downloaded_files": downloaded_files
        }
