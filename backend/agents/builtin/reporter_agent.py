"""
Reporter Agent - 报告官（深度优化版 v2.1）

负责整合所有智能体的输出，生成高质量的最终报告
"""
import json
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
    default_temperature = 0.4
    prompt_template = "reporter_final_report"

    def _register_capabilities(self) -> None:
        self.add_capability(AgentCapability(
            name="report_synthesis",
            description="整合多源信息生成综合报告",
            version="2.1.0"
        ))
        self.add_capability(AgentCapability(
            name="visual_narrative",
            description="将数据和洞察转化为叙事",
            version="2.1.0"
        ))
        self.add_capability(AgentCapability(
            name="audience_adaptation",
            description="根据受众调整报告深度和语言",
            version="2.1.0"
        ))
        self.add_capability(AgentCapability(
            name="actionable_insights",
            description="将洞察转化为可执行的建议",
            version="2.1.0"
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
                - insights: 分析洞察（可选）
        """
        query = input_data.get("query", "")
        execution_result = input_data.get("execution_result", {})
        generated_files = input_data.get("generated_files", [])
        downloaded_files = input_data.get("downloaded_files", [])

        # 从共享上下文获取洞察
        insights = self.context.get_shared("analysis_insights", {})

        # 获取执行计划摘要
        plan = self.context.get_shared("execution_plan", {})

        # 智能裁剪输出
        stdout = execution_result.get("stdout", "")
        truncated_stdout = self._smart_truncate(stdout, max_chars=2000)

        # 准备报告上下文
        report_context = self._prepare_report_context(
            query=query,
            plan=plan,
            insights=insights,
            generated_files=generated_files,
            downloaded_files=downloaded_files,
            stdout=truncated_stdout
        )

        # 确定报告受众类型（默认是业务决策者）
        audience_type = self._detect_audience(query)

        system_prompt = f"""你是一位专业的商业智能报告撰写专家，拥有 10 年咨询行业经验。
你最擅长将复杂的数据分析结果转化为清晰、有说服力、可执行的商业报告。

受众类型：{audience_type}

报告结构：
# 📊 数据分析报告

## 🎯 执行摘要
- 2-3 句话的核心结论
- 关键数字亮点

## 📋 任务概述
- 分析目标
- 数据来源
- 分析方法

## 🔍 数据概览
- 数据基本情况（行数、字段数、时间范围等）
- 数据质量评估（缺失率、异常值情况）

## 💡 核心发现
（突出最关键的 3-5 个发现，每个发现配数据支撑，按重要性排序）

## 📈 趋势与模式
- 重要趋势及其业务含义
- 识别到的模式和规律

## ⚠️ 风险与警示
- 异常数据点
- 需要关注的问题
- 潜在风险

## 🚀 行动建议
优先级排序：
- 🟥 高优先级：立即执行
- 🟧 中优先级：近期执行
- 🟩 低优先级：长期优化

## 📎 附录
- 生成的文件与图表列表
- 技术说明
- 数据来源说明

写作要求：
1. 语言专业、精炼、有洞察力
2. 使用 Emoji 增强可读性，但不要过度使用
3. 重点突出，避免堆砌信息
4. 每个结论都要有数据支撑
5. 给出具体、可执行的建议
6. 使用分级标题保持结构清晰

直接输出 Markdown 格式的报告，不要任何额外说明。"""

        user_prompt = self._format_user_prompt(report_context)

        final_report = self._llm_invoke(system_prompt, user_prompt)

        # 保存报告到上下文
        self.context.set_shared("final_report", final_report)

        # 计算报告质量分数
        quality_score = self._calculate_report_quality(final_report)

        return {
            "success": True,
            "summary": "报告生成完成",
            "report": final_report,
            "report_length": len(final_report),
            "generated_files": generated_files,
            "downloaded_files": downloaded_files,
            "quality_score": quality_score,
            "audience_type": audience_type
        }

    def _prepare_report_context(
        self,
        query: str,
        plan: Dict,
        insights: Dict,
        generated_files: List[str],
        downloaded_files: List[Dict],
        stdout: str
    ) -> Dict[str, Any]:
        """准备报告上下文，整合所有信息"""
        return {
            "query": query,
            "plan_summary": plan.get("task_summary", query),
            "complexity": plan.get("complexity_assessment", {}).get("level", "unknown"),
            "insights": insights,
            "insights_count": {
                "key_findings": len(insights.get("key_findings", [])),
                "trends": len(insights.get("trends", [])),
                "anomalies": len(insights.get("anomalies", [])),
                "recommendations": len(insights.get("recommendations", []))
            },
            "generated_files": generated_files,
            "downloaded_files": downloaded_files,
            "plot_files": [f for f in generated_files if f.endswith('.png')],
            "stdout_summary": stdout
        }

    def _format_user_prompt(self, context: Dict[str, Any]) -> str:
        """格式化用户提示词"""
        parts = [f"用户查询：{context['query']}"]

        if context['plan_summary'] != context['query']:
            parts.append(f"任务摘要：{context['plan_summary']}")

        # 下载的文件
        if context['downloaded_files']:
            files_str = json.dumps(context['downloaded_files'], ensure_ascii=False)
            parts.append(f"\n下载的数据文件：{files_str}")

        # 生成的文件
        parts.append(f"\n生成的文件数：{len(context['generated_files'])}")
        parts.append(f"生成的图表数：{len(context['plot_files'])}")

        # 洞察摘要
        if context['insights']:
            parts.append(f"\n洞察摘要：")
            parts.append(f"  - 关键发现：{context['insights_count']['key_findings']} 条")
            parts.append(f"  - 趋势识别：{context['insights_count']['trends']} 条")
            parts.append(f"  - 异常检测：{context['insights_count']['anomalies']} 条")
            parts.append(f"  - 行动建议：{context['insights_count']['recommendations']} 条")

            # 包含完整的洞察 JSON（智能裁剪）
            insights_json = json.dumps(context['insights'], ensure_ascii=False, indent=2)
            parts.append(f"\n深度洞察详情：\n{self._truncate_text(insights_json, max_chars=3000)}")

        # 执行输出摘要
        if context['stdout_summary']:
            parts.append(f"\n代码执行输出摘要：\n{context['stdout_summary']}")

        parts.append("\n请生成最终的分析报告，确保专业、深入、可执行。")

        return "\n".join(parts)

    def _detect_audience(self, query: str) -> str:
        """根据查询内容检测报告受众类型"""
        query_lower = query.lower()

        # 高管/决策者
        executive_keywords = ["ceo", "高管", "老板", "汇报", "总结", "决策", "战略", "年度", "季度"]
        if any(kw in query_lower for kw in executive_keywords):
            return "executive"

        # 数据分析师/技术人员
        analyst_keywords = ["sql", "查询", "代码", "技术", "实现", "算法", "模型", "统计"]
        if any(kw in query_lower for kw in analyst_keywords):
            return "technical"

        # 业务经理/运营人员
        business_keywords = ["运营", "营销", "销售", "业务", "市场", "增长", "客户"]
        if any(kw in query_lower for kw in business_keywords):
            return "business"

        # 默认：通用业务决策者
        return "general"

    def _calculate_report_quality(self, report: str) -> float:
        """计算报告质量分数（0-100）"""
        score = 0.0

        # 长度：至少 500 字符才有可能是好报告
        if len(report) >= 500:
            score += 20
        elif len(report) >= 300:
            score += 10

        # 检查关键章节是否存在
        key_sections = ["执行摘要", "核心发现", "行动建议", "趋势"]
        found_sections = sum(1 for s in key_sections if s in report)
        score += found_sections * 10

        # 检查标题结构
        heading_marks = report.count("## ")
        score += min(heading_marks * 5, 20)

        # 检查数据支撑迹象
        if any(char in report for char in ["%", "个", "万", "亿", "元"]):
            score += 15

        # 检查可执行建议迹象
        if any(word in report for word in ["建议", "应该", "需要", "可以"]):
            score += 15

        # 检查 emoji 使用（适度加分）
        emoji_count = sum(1 for c in report if ord(c) > 100000)
        if 3 <= emoji_count <= 20:
            score += 10
        elif emoji_count > 0:
            score += 5

        return min(score, 100)
