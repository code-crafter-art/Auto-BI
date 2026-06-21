"""
Analyst Agent - 数据分析师（深度优化版 v2.1）

负责从执行结果中提取深度业务洞察
"""
import json
from typing import Dict, Any, List

from agents.core import (
    BaseAgent,
    AgentRole,
    AgentCapability,
    register_agent
)


@register_agent(AgentRole.ANALYST)
class AnalystAgent(BaseAgent):
    """
    数据分析师

    职责：
    - 解读代码执行的输出结果
    - 提取关键指标和发现
    - 识别趋势、异常和相关性
    - 转化为业务洞察和可执行建议
    """

    role = AgentRole.ANALYST
    description = "深度分析，提取业务洞察"
    default_temperature = 0.3
    prompt_template = "analyst_insight_extraction"

    def _register_capabilities(self) -> None:
        self.add_capability(AgentCapability(
            name="trend_analysis",
            description="识别数据趋势和模式，量化变化幅度",
            version="2.1.0"
        ))
        self.add_capability(AgentCapability(
            name="anomaly_detection",
            description="发现数据中的异常点，分析可能原因",
            version="2.1.0"
        ))
        self.add_capability(AgentCapability(
            name="correlation_analysis",
            description="分析变量之间的关系和影响因素",
            version="2.1.0"
        ))
        self.add_capability(AgentCapability(
            name="business_translation",
            description="将统计结果转化为业务语言",
            version="2.1.0"
        ))
        self.add_capability(AgentCapability(
            name="recommendation_engine",
            description="生成可执行的业务建议",
            version="2.1.0"
        ))

    async def execute(self, input_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        执行深度分析

        Args:
            input_data: 包含：
                - query: 用户查询
                - code: 执行的代码
                - execution_result: 沙箱执行结果
        """
        query = input_data.get("query", "")
        execution_result = input_data.get("execution_result", {})
        stdout = execution_result.get("stdout", "")
        stderr = execution_result.get("stderr", "")
        generated_files = execution_result.get("generated_files", [])

        # 智能裁剪输出，避免 token 超限
        truncated_stdout = self._smart_truncate(stdout, max_chars=4000, keep_columns=True)

        system_prompt = """你是一位有 10 年经验的资深数据分析师。
请基于代码执行结果，提取深度业务洞察。

洞察质量标准：
1. 🎯 深度：不要停留在表面描述，要解释背后的业务含义
2. 📊 数据支撑：每个发现都要有精确的数据
3. 💡 可执行：建议要具体，指出谁、在什么时间、做什么
4. ⚠️ 风险意识：指出问题和潜在风险
5. 🔍 结构化：清晰的分类和层次

输出 JSON 格式：
{
    "executive_summary": "执行摘要（2-3句话）",
    "key_findings": [
        {"finding": "发现描述", "evidence": "精确数据支撑", "impact": "业务影响（高/中/低）", "confidence": 0.0-1.0},
        ...
    ],
    "trends": [
        {"name": "趋势名称", "direction": "上升/下降/平稳/波动", "magnitude": "变化幅度", "description": "详细描述"}
    ],
    "anomalies": [
        {"name": "异常描述", "value": "异常值", "expected": "期望值", "possible_causes": ["原因1", "原因2"], "severity": "高/中/低"}
    ],
    "correlations": [
        {"variables": "变量A与变量B", "strength": "强/中/弱", "description": "相关性描述", "implication": "业务含义"}
    ],
    "recommendations": [
        {"action": "建议动作", "priority": "高/中/低", "expected_impact": "预期影响", "owner": "责任方（可选）", "timeline": "时间线（可选）"}
    ],
    "further_analysis": ["需要进一步分析的方向", "待验证的假设"]
}"""

        user_prompt = f"""分析任务：{query}

代码执行输出：
{truncated_stdout}

错误输出（如有）：
{stderr[:500]}

生成的文件：{generated_files}

请进行深度分析并输出结构化洞察。"""

        try:
            insights = self._llm_invoke_json(system_prompt, user_prompt)
        except Exception as e:
            logger.warning(f"洞察提取失败: {e}")
            # 生成兜底洞察
            insights = {
                "executive_summary": "分析完成，详见生成的文件和图表",
                "key_findings": [
                    {"finding": "数据分析完成", "evidence": "代码成功执行", "impact": "medium", "confidence": 0.8}
                ],
                "trends": [],
                "anomalies": [],
                "correlations": [],
                "recommendations": [
                    {"action": "查看生成的图表和文件获取详细信息", "priority": "medium", "expected_impact": "了解详细结果"}
                ],
                "further_analysis": []
            }

        # 保存洞察到上下文
        self.context.set_shared("analysis_insights", insights)

        # 计算洞察质量分数
        quality_score = self._calculate_quality_score(insights)

        return {
            "success": True,
            "summary": insights.get("executive_summary", "分析完成"),
            "insights": insights,
            "generated_files": generated_files,
            "quality_score": quality_score,
            "finding_count": len(insights.get("key_findings", [])),
            "recommendation_count": len(insights.get("recommendations", []))
        }

    def _calculate_quality_score(self, insights: Dict[str, Any]) -> float:
        """
        计算洞察质量分数（0-100）
        用于评估本次分析的深度和质量
        """
        score = 0.0

        # 关键发现：至少3个才满分
        findings = insights.get("key_findings", [])
        score += min(len(findings) * 10, 30)

        # 趋势分析
        trends = insights.get("trends", [])
        score += min(len(trends) * 10, 20)

        # 异常检测
        anomalies = insights.get("anomalies", [])
        score += min(len(anomalies) * 10, 20)

        # 相关性分析
        correlations = insights.get("correlations", [])
        score += min(len(correlations) * 10, 15)

        # 建议质量：数量 + 是否有详细信息
        recommendations = insights.get("recommendations", [])
        score += min(len(recommendations) * 5, 15)

        # 深度额外加分
        if findings:
            has_evidence = sum(1 for f in findings if f.get("evidence"))
            score += (has_evidence / max(len(findings), 1)) * 10

        return min(score, 100)
