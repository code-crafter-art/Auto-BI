"""
Analyst Agent - 数据分析师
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

    def _register_capabilities(self) -> None:
        self.add_capability(AgentCapability(
            name="trend_analysis",
            description="识别数据趋势和模式"
        ))
        self.add_capability(AgentCapability(
            name="anomaly_detection",
            description="发现数据中的异常点"
        ))
        self.add_capability(AgentCapability(
            name="correlation_analysis",
            description="分析变量之间的相关性"
        ))

    async def execute(self, input_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        执行深度分析

        Args:
            input_data: 包含：
                - query: 用户查询
                - code: 执行的代码
                - execution_result: 沙箱执行结果

        Returns:
            结构化的分析洞察
        """
        query = input_data.get("query", "")
        execution_result = input_data.get("execution_result", {})
        stdout = execution_result.get("stdout", "")
        stderr = execution_result.get("stderr", "")
        generated_files = execution_result.get("generated_files", [])

        system_prompt = """你是一位有 10 年经验的资深数据分析师。
请基于代码执行结果，提取深度业务洞察。

请输出 JSON 格式的分析结果：
{
    "executive_summary": "1-2 句话的执行摘要",
    "key_findings": [
        {"finding": "关键发现描述", "evidence": "数据支撑", "impact": "业务影响"},
        ...
    ],
    "trends_identified": ["趋势1", "趋势2"],
    "anomalies": ["异常点1", "异常点2"],
    "correlations": ["相关性发现"],
    "recommendations": ["可执行建议1", "建议2"],
    "further_analysis": ["需要进一步分析的方向"]
}

要求：
1. 每个发现都要有数据支撑
2. 洞察力要有深度，不要停留在表面
3. 建议要具体、可执行
4. 语言要专业但不晦涩"""

        user_prompt = f"""分析任务：{query}

代码执行输出：
{stdout[:3000]}

错误输出（如有）：
{stderr[:1000]}

生成的文件：{generated_files}

请进行深度分析并输出结构化洞察。"""

        try:
            response = self._llm_invoke(system_prompt, user_prompt, json_mode=True)
            insights = json.loads(response)
        except (json.JSONDecodeError, Exception) as e:
            insights = {
                "executive_summary": "分析完成，详见生成的文件和图表",
                "key_findings": [],
                "trends_identified": [],
                "anomalies": [],
                "correlations": [],
                "recommendations": [],
                "further_analysis": [],
                "_parse_error": str(e)
            }

        # 保存洞察到上下文
        self.context.set_shared("analysis_insights", insights)

        return {
            "success": True,
            "summary": insights.get("executive_summary", "分析完成"),
            "insights": insights,
            "generated_files": generated_files
        }
