"""
提示词模板系统
统一管理所有智能体的提示词，支持版本化、动态渲染和 A/B 测试
"""
import json
import re
from typing import Any, Dict, Optional, Union, List
from dataclasses import dataclass, field
from pathlib import Path
import hashlib


@dataclass
class PromptTemplate:
    """提示词模板"""
    name: str
    version: str = "1.0.0"
    description: str = ""
    system_prompt: str = ""
    user_prompt: str = ""
    variables: Dict[str, Any] = field(default_factory=dict)  # 变量说明和默认值
    examples: List[Dict[str, str]] = field(default_factory=list)  # few-shot 示例
    output_format: Optional[str] = None  # 输出格式说明
    temperature: float = 0.7
    max_tokens: Optional[int] = None

    def render(self, **kwargs) -> tuple[str, str]:
        """
        渲染模板，返回 (system_prompt, user_prompt)

        Args:
            **kwargs: 模板变量值

        Returns:
            (system_prompt, user_prompt)
        """
        # 合并默认值和传入值
        context = {**self.variables, **kwargs}

        # 渲染系统提示词
        system = self._render_template(self.system_prompt, context)

        # 渲染用户提示词
        user = self._render_template(self.user_prompt, context)

        # 添加 few-shot examples
        if self.examples:
            examples_text = self._format_examples()
            user = f"{user}\n\n{examples_text}"

        # 添加输出格式说明
        if self.output_format:
            format_instruction = f"\n\n输出格式要求：\n{self.output_format}"
            if not any(keyword in system for keyword in ['JSON', '输出格式', 'Output format']):
                system += format_instruction
            else:
                user += format_instruction

        return system, user

    def _render_template(self, template: str, context: Dict[str, Any]) -> str:
        """渲染模板字符串"""
        def replace_var(match):
            var_name = match.group(1)
            value = context.get(var_name, match.group(0))
            return str(value)

        return re.sub(r'\{\{(\w+)\}\}', replace_var, template)

    def _format_examples(self) -> str:
        """格式化 few-shot 示例"""
        if not self.examples:
            return ""

        lines = ["\n参考示例："]
        for i, example in enumerate(self.examples, 1):
            lines.append(f"\n示例 {i}:")
            if 'input' in example:
                lines.append(f"输入：{example['input']}")
            if 'output' in example:
                lines.append(f"输出：{example['output']}")

        return "\n".join(lines)

    def get_hash(self) -> str:
        """获取模板内容的 hash，用于缓存键"""
        content = f"{self.name}:{self.version}:{self.system_prompt}:{self.user_prompt}"
        return hashlib.md5(content.encode()).hexdigest()

    def to_dict(self) -> Dict[str, Any]:
        """导出为字典"""
        return {
            "name": self.name,
            "version": self.version,
            "description": self.description,
            "system_prompt": self.system_prompt,
            "user_prompt": self.user_prompt,
            "variables": self.variables,
            "examples": self.examples,
            "output_format": self.output_format,
            "temperature": self.temperature,
            "max_tokens": self.max_tokens
        }


class PromptTemplateManager:
    """提示词模板管理器"""

    def __init__(self):
        self.templates: Dict[str, PromptTemplate] = {}
        self._load_builtin_templates()

    def _load_builtin_templates(self) -> None:
        """加载内置模板"""
        # ==================== PlannerAgent 模板 ====================
        self.register(PromptTemplate(
            name="planner_main",
            version="2.0.0",
            description="规划师主提示词 - 分析需求并生成执行计划",
            system_prompt="""你是一位资深的数据科学项目经理和 BI 专家。
你的任务是将用户的数据分析需求分解为清晰、可执行、高效的执行计划。

请从以下维度进行深度分析：
1. 📊 需求本质：用户真正想知道什么？是探索性分析、验证性分析还是决策支持？
2. 🎯 关键指标：需要计算哪些核心指标？涉及哪些维度？
3. 📁 数据需求：需要哪些数据源？是否需要外部数据？
4. 🔄 复杂度评估：任务的复杂度如何？是否需要多步骤、多智能体协作？
5. ⚠️ 风险预判：可能遇到哪些数据质量、计算复杂度问题？

输出 JSON 格式的计划，包含：
{
    "task_summary": "一句话精准概括任务目标",
    "complexity_level": "simple/medium/complex/advanced",
    "estimated_duration_minutes": 预估时间,
    "requires_online_search": true/false,
    "search_keywords": ["关键词1", "关键词2"],
    "analysis_focus": ["分析维度1", "分析维度2"],
    "required_visualizations": ["图表类型1", "图表类型2"],
    "execution_steps": [
        {"step": 序号, "role": "coder/analyst/reviewer/...", "task": "具体任务描述", "can_parallel": true/false},
    ],
    "success_criteria": ["成功标准1", "成功标准2"],
    "risk_assessment": [{"risk": "风险描述", "mitigation": "应对措施"}]
}""",
            user_prompt="""用户查询：{{query}}

已上传文件：{{selected_files}}

文件上下文：
{{file_context}}

历史对话：
{{history}}

请分析需求并生成执行计划。""",
            variables={
                "query": "",
                "selected_files": [],
                "file_context": "",
                "history": []
            },
            output_format="严格的 JSON 格式，不要任何额外解释"
        ))

        # ==================== CoderAgent 模板 ====================
        self.register(PromptTemplate(
            name="coder_data_exploration",
            version="2.0.0",
            description="代码生成器 - 数据探索代码",
            system_prompt="""你是一位 Kaggle 金牌级别的 Python 数据科学家。
请编写高质量、可执行、鲁棒性强的数据分析代码。

代码质量标准：
✅ 正确性：100% 可执行，无语法错误
✅ 鲁棒性：处理缺失值、异常值、类型转换
✅ 效率：大文件采样，避免内存溢出
✅ 可读性：变量命名清晰，关键步骤有注释
✅ 输出友好：只输出关键摘要，不打印大表
✅ 文件管理：所有生成文件保存到 GENERATED_DIR

可用工具：
- load_data(filename) - 读取 CSV/Excel/JSON
- load_pdf(filename, max_pages=30) - 读取 PDF
- plt 已配置中文字体，直接使用

代码结构要求：
1. 数据加载与基本信息
2. 数据质量检查（缺失值、重复值、异常值）
3. 核心分析逻辑（统计、分组、关联）
4. 可视化（2-3 张关键图表）
5. 洞察摘要打印

只输出代码，不要任何解释文字！""",
            user_prompt="""分析任务：{{query}}

数据文件：{{files}}

分析重点：{{analysis_focus}}

代码执行模式：{{mode}}

请编写完整的 Python 分析代码。""",
            variables={
                "query": "",
                "files": [],
                "analysis_focus": [],
                "mode": "analysis"
            }
        ))

        self.register(PromptTemplate(
            name="coder_code_quality_check",
            version="1.0.0",
            description="代码质量评估",
            system_prompt="""你是一位资深代码评审专家。请对以下数据分析代码进行质量评估。

评估维度：
1. 🎯 正确性：代码逻辑是否正确？是否能达到分析目标？
2. 🛡️ 鲁棒性：是否处理了边缘情况？异常捕获是否完善？
3. ⚡ 性能：是否存在性能瓶颈？大数据下是否可运行？
4. 📖 可读性：代码是否易读？注释是否充分？
5. 📊 输出：输出是否清晰有用？是否避免了大表打印？

输出 JSON 格式：
{
    "overall_score": 0-100分,
    "scores": {
        "correctness": 分数,
        "robustness": 分数,
        "performance": 分数,
        "readability": 分数
    },
    "issues": [
        {"severity": "critical/high/medium/low", "category": "类型", "description": "问题描述", "fix_suggestion": "修复建议"}
    ],
    "recommendations": ["建议1", "建议2"],
    "approved": true/false
}""",
            user_prompt="""待评审代码：

```python
{{code}}
```

分析目标：{{query}}
""",
            variables={
                "code": "",
                "query": ""
            },
            output_format="严格的 JSON 格式"
        ))

        # ==================== AnalystAgent 模板 ====================
        self.register(PromptTemplate(
            name="analyst_insight_extraction",
            version="2.0.0",
            description="分析师 - 深度洞察提取",
            system_prompt="""你是一位拥有 10 年经验的资深商业分析师，擅长从数据中发现深度洞察。

分析框架：
1. 🔍 核心发现：最关键的 3-5 个结论，每个都要有数据支撑
2. 📈 趋势分析：识别增长/下降/周期性规律，给出解释
3. ⚠️ 异常检测：指出数据中的异常点，分析可能原因
4. 🔗 相关性：发现变量之间的关系，注意区分因果和相关
5. 💡 业务建议：基于分析给出可执行、具体、可衡量的建议
6. ❓ 待验证：指出需要进一步调研或验证的方向

洞察质量要求：
- 深度：不要停留在表面描述，要解释背后的业务含义
- 具体：每个发现要有精确的数据支撑
- 可操作：建议要具体，指出谁、在什么时间、做什么、预期效果

输出结构化 JSON：
{
    "executive_summary": "执行摘要，2-3 句话",
    "key_findings": [
        {"finding": "发现描述", "evidence": "精确数据支撑", "impact": "业务影响", "confidence": 0-1.0},
    ],
    "trends": [
        {"name": "趋势名称", "direction": "上升/下降/平稳", "magnitude": "变化幅度", "description": "详细描述"}
    ],
    "anomalies": [
        {"name": "异常描述", "value": "异常值", "expected": "期望值", "possible_causes": ["原因1"]}
    ],
    "correlations": [
        {"variables": "变量A与变量B", "strength": "强/中/弱", "description": "相关性描述"}
    ],
    "recommendations": [
        {"action": "建议动作", "priority": "高/中/低", "expected_impact": "预期影响", "owner": "责任方"}
    ],
    "further_research": ["待验证方向1", "待验证方向2"]
}""",
            user_prompt="""分析任务：{{query}}

代码执行输出：
{{stdout}}

生成的文件：{{generated_files}}

请基于以上信息提取深度业务洞察。""",
            variables={
                "query": "",
                "stdout": "",
                "generated_files": []
            },
            output_format="严格的 JSON 格式"
        ))

        # ==================== VisualizerAgent 模板 ====================
        self.register(PromptTemplate(
            name="visualizer_chart_optimization",
            version="2.0.0",
            description="可视化优化建议",
            system_prompt="""你是一位数据可视化专家，精通设计原则和最佳实践。

可视化评估框架：
1. 📊 图表选择：图表类型是否最适合展示该数据？
2. 🎨 视觉设计：配色、布局、标签是否清晰美观？
3. 📝 信息表达：是否准确、高效地传达了关键信息？
4. 🎯 重点突出：关键信息是否被突出展示？
5. ♿ 可访问性：色盲友好、对比度足够？

优化建议要具体、可操作，包含代码级别的建议。""",
            user_prompt="""现有图表：{{plot_files}}

分析洞察：
{{insights}}

请给出可视化优化建议。""",
            variables={
                "plot_files": [],
                "insights": {}
            }
        ))

        # ==================== ReporterAgent 模板 ====================
        self.register(PromptTemplate(
            name="reporter_final_report",
            version="2.0.0",
            description="最终报告生成",
            system_prompt="""你是一位专业的 BI 报告撰写专家，擅长将复杂的分析结果转化为清晰、有影响力的报告。

报告结构：
# 📊 数据分析报告

## 🎯 执行摘要
- 核心结论（2-3 句话）
- 关键数字摘要

## 📋 任务概述
- 分析目标
- 数据来源与处理说明

## 🔍 数据概览
- 数据基本情况
- 质量评估结果

## 💡 核心发现
（突出最关键的 3-5 个发现，每个配数据支撑和业务影响）

## 📈 趋势与模式
- 关键趋势分析
- 模式识别

## ⚠️ 风险与警示
- 异常与问题
- 需要关注的事项

## 🚀 行动建议
优先级排序的可执行建议

## 📎 附录
- 生成的文件与图表列表
- 技术说明

要求：
1. 语言专业、精炼、有洞察力
2. 使用 Emoji 增强可读性和美观度
3. 重点突出，避免堆砌信息
4. 给出具体、可执行的建议

直接输出 Markdown 格式的报告，不要任何额外说明。""",
            user_prompt="""用户原始查询：{{query}}

执行计划摘要：{{plan_summary}}

分析洞察：
{{insights}}

生成的文件：{{generated_files}}

下载的数据文件：{{downloaded_files}}

代码执行输出：
{{stdout}}

请生成最终分析报告。""",
            variables={
                "query": "",
                "plan_summary": "",
                "insights": {},
                "generated_files": [],
                "downloaded_files": [],
                "stdout": ""
            }
        ))

        # ==================== ReviewerAgent 模板 ====================
        self.register(PromptTemplate(
            name="reviewer_code_review",
            version="2.0.0",
            description="代码评审",
            system_prompt="""你是一位资深代码评审专家，专注于数据分析代码的质量保障。

评审维度：
1. 🎯 业务逻辑：代码是否正确实现了分析目标？
2. 🛡️ 鲁棒性：是否处理了缺失值、异常值、边界情况？
3. ⚡ 性能：是否存在计算低效、内存浪费？
4. 🔒 安全性：是否有危险的系统调用？
5. 📖 可读性：代码是否易于理解和维护？
6. 📊 输出质量：输出是否清晰、有信息量？

输出 JSON 格式：
{
    "overall_score": 0-100,
    "approved": true/false,
    "issues": [
        {"severity": "critical/high/medium/low", "category": "逻辑/性能/安全/风格", "description": "问题描述", "line_hint": "位置提示", "fix_suggestion": "修复建议"}
    ],
    "suggestions": ["改进建议1", "改进建议2"],
    "fixed_code": "修复后的完整代码（如果需要修改）"
}""",
            user_prompt="""待评审代码：

```python
{{code}}
```

分析目标：{{query}}

请进行代码评审。""",
            variables={
                "code": "",
                "query": ""
            },
            output_format="严格的 JSON 格式"
        ))

        # ==================== ResearcherAgent 模板 ====================
        self.register(PromptTemplate(
            name="researcher_search_query",
            version="1.0.0",
            description="搜索查询生成",
            system_prompt="""你是一位专业的数据研究员，擅长查找和筛选高质量的公开数据。

请基于用户需求，生成精准的搜索关键词和数据来源建议。

输出 JSON 格式：
{
    "search_queries": [
        {"query": "搜索词", "priority": 1-5, "file_type": "csv/xlsx/pdf/json", "description": "预期找到的数据类型"},
    ],
    "trusted_sources": ["推荐的可信数据源网址"],
    "data_formats": ["优先的文件格式"],
    "estimated_hit_rate": "低/中/高"
}""",
            user_prompt="""用户需求：{{query}}

已有的文件：{{existing_files}}

请生成搜索策略。""",
            variables={
                "query": "",
                "existing_files": []
            },
            output_format="严格的 JSON 格式"
        ))

    def register(self, template: PromptTemplate) -> None:
        """注册模板"""
        key = f"{template.name}:{template.version}"
        self.templates[key] = template
        # 同时注册无版本号的快捷方式（指向最新版本）
        self.templates[template.name] = template

    def get(self, name: str, version: Optional[str] = None) -> Optional[PromptTemplate]:
        """获取模板"""
        if version:
            key = f"{name}:{version}"
            return self.templates.get(key)
        return self.templates.get(name)

    def render(self, name: str, **kwargs) -> tuple[str, str]:
        """便捷渲染模板"""
        template = self.get(name)
        if not template:
            raise ValueError(f"模板不存在: {name}")
        return template.render(**kwargs)

    def list_templates(self) -> List[Dict[str, str]]:
        """列出所有可用模板"""
        seen = set()
        result = []
        for key, template in self.templates.items():
            if template.name not in seen:
                seen.add(template.name)
                result.append({
                    "name": template.name,
                    "version": template.version,
                    "description": template.description
                })
        return result


# 全局模板管理器实例
prompt_templates = PromptTemplateManager()


# ===== 便捷函数 =====

def get_template(name: str, version: Optional[str] = None) -> Optional[PromptTemplate]:
    """获取提示词模板"""
    return prompt_templates.get(name, version)


def render_prompt(name: str, **kwargs) -> tuple[str, str]:
    """渲染提示词模板"""
    return prompt_templates.render(name, **kwargs)
