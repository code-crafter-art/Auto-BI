"""
多智能体具体实现
包含 7 个专业角色：Planner、Researcher、Coder、Reviewer、Analyst、Visualizer、Reporter
"""
import json
import os
import re
from typing import Dict, List, Any, Optional

from .base import (
    BaseAgent, AgentRole, AgentContext, Message, MessageType
)
from services.web_file_searcher import get_web_file_searcher
from services.code_sandbox import execute_code


# ============================================================================
# 1. 📋 Planner Agent - 任务规划师
# ============================================================================

class PlannerAgent(BaseAgent):
    """任务规划师 - 负责理解需求，分解任务，协调整个工作流"""

    def __init__(self, context: AgentContext):
        super().__init__(AgentRole.PLANNER, context)

    async def execute(self, input_data: Dict[str, Any]) -> Dict[str, Any]:
        query = input_data.get("query", "")
        selected_files = input_data.get("selected_files", [])

        system_prompt = """你是一位资深数据科学项目规划师。你的任务是将用户的数据分析需求分解为清晰、可执行的步骤。

请分析用户需求，从以下角度进行任务分解：
1. 🔍 数据检索阶段：是否需要搜索外部数据？需要哪些类型的数据？
2. 📊 数据理解阶段：数据结构是什么？需要哪些预处理？
3. 💻 代码实现阶段：需要写哪些分析代码？核心逻辑是什么？
4. ✅ 质量保障阶段：需要哪些检查和验证？
5. 📈 可视化阶段：需要哪些图表来展示结果？
6. 📝 报告输出阶段：最终报告应包含哪些内容？

输出 JSON 格式：
{
    "task_summary": "对用户需求的一句话总结",
    "requires_online_search": true/false,
    "search_keywords": ["关键词1", "关键词2"],
    "preferred_file_types": ["pdf", "csv"],
    "analysis_focus": ["分析重点1", "分析重点2"],
    "required_visualizations": ["图表类型1", "图表类型2"],
    "execution_plan": [
        {"step": 1, "role": "researcher/coder/analyst", "task": "具体任务描述"},
        {"step": 2, "...": "..."}
    ],
    "success_criteria": ["成功标准1", "成功标准2"]
}
"""

        file_context = f"\n用户已上传文件: {selected_files}" if selected_files else "\n用户未上传文件，需要考虑搜索外部数据"
        user_prompt = f"用户需求: {query}{file_context}\n\n请给出详细的任务分解计划。"

        response = self.llm_invoke(system_prompt, user_prompt, json_mode=True)

        try:
            plan = json.loads(response)
        except json.JSONDecodeError:
            # 兜底计划
            plan = {
                "task_summary": query,
                "requires_online_search": not selected_files,
                "search_keywords": [query],
                "preferred_file_types": ["pdf", "csv", "xlsx"],
                "analysis_focus": ["数据概览", "关键趋势", "异常检测"],
                "required_visualizations": ["柱状图", "趋势图"],
                "execution_plan": [
                    {"step": 1, "role": "researcher", "task": "检索相关数据文件"},
                    {"step": 2, "role": "coder", "task": "编写数据分析代码"},
                    {"step": 3, "role": "reviewer", "task": "审查并优化代码"},
                    {"step": 4, "role": "analyst", "task": "执行深度分析并提取洞察"},
                    {"step": 5, "role": "visualizer", "task": "生成可视化图表"},
                    {"step": 6, "role": "reporter", "task": "整合并生成最终报告"}
                ],
                "success_criteria": ["代码执行成功", "生成有价值的洞察", "图表清晰美观"]
            }

        self.context.set_data("execution_plan", plan)
        self.context.set_data("analysis_focus", plan.get("analysis_focus", []))

        return {
            "planner_decision": plan,
            "next_role": self._get_next_role(plan)
        }

    def _get_next_role(self, plan: Dict) -> AgentRole:
        """根据计划决定下一个执行的角色"""
        requires_search = plan.get("requires_online_search", False)

        if requires_search:
            return AgentRole.RESEARCHER
        else:
            return AgentRole.CODER


# ============================================================================
# 2. 🔍 Researcher Agent - 数据检索员
# ============================================================================

class ResearcherAgent(BaseAgent):
    """数据检索专家 - 负责全网搜索、文件下载、数据源查找"""

    def __init__(self, context: AgentContext):
        super().__init__(AgentRole.RESEARCHER, context)
        self.searcher = get_web_file_searcher()

    async def execute(self, input_data: Dict[str, Any]) -> Dict[str, Any]:
        query = input_data.get("query", "")
        upload_dir = self.context.user_upload_dir

        # 获取规划师的建议
        plan = self.context.get_data("execution_plan", {})
        search_keywords = plan.get("search_keywords", [query])
        file_types = plan.get("preferred_file_types", ["pdf", "csv"])

        search_results = []
        downloaded_files = []

        # 使用多个关键词搜索
        for keyword in search_keywords[:3]:
            for file_type in file_types[:2]:
                try:
                    results = self.searcher.search_files(
                        keyword,
                        file_type=file_type,
                        max_results=3
                    )
                    search_results.extend(results)
                except Exception as e:
                    self.context.log_execution(
                        self.role,
                        "search_failed",
                        "warning",
                        f"{keyword} ({file_type}) 搜索失败: {e}"
                    )

        # 去重
        seen_urls = set()
        unique_results = []
        for r in search_results:
            if r['url'] not in seen_urls:
                seen_urls.add(r['url'])
                unique_results.append(r)

        # 下载最相关的文件（最多 3 个）
        for file_info in unique_results[:3]:
            try:
                filename = self.searcher.download_file(file_info['url'], upload_dir)
                if filename:
                    downloaded_files.append({
                        "filename": filename,
                        "title": file_info['title'],
                        "url": file_info['url'],
                        "file_type": file_info['file_type']
                    })
            except Exception as e:
                self.context.log_execution(
                    self.role,
                    "download_failed",
                    "warning",
                    f"{file_info['title'][:30]} 下载失败: {e}"
                )

        self.context.set_data("downloaded_files", downloaded_files)
        self.context.set_data("search_results", unique_results)

        return {
            "search_count": len(unique_results),
            "downloaded_count": len(downloaded_files),
            "downloaded_files": downloaded_files,
            "search_summary": f"搜索到 {len(unique_results)} 个相关文件，成功下载 {len(downloaded_files)} 个"
        }


# ============================================================================
# 3. 💻 Coder Agent - 代码工程师
# ============================================================================

class CoderAgent(BaseAgent):
    """代码工程师 - 专门生成高质量、可执行的数据分析代码"""

    def __init__(self, context: AgentContext):
        super().__init__(AgentRole.CODER, context)

    async def execute(self, input_data: Dict[str, Any]) -> Dict[str, Any]:
        query = input_data.get("query", "")
        file_block = input_data.get("file_block", "")
        mode = input_data.get("mode", "analysis")
        output_type = input_data.get("output_type", "auto")

        # 获取分析重点
        analysis_focus = self.context.get_data("analysis_focus", [])
        focus_str = "\n".join([f"- {f}" for f in analysis_focus]) if analysis_focus else "全面数据分析"

        system_prompt = f"""你是一位获得过 Kaggle 竞赛金牌的资深 Python 数据科学家。你的代码质量标准：

✅ **正确性**：代码必须能在沙箱环境中无错误执行
✅ **健壮性**：处理缺失值、异常值、类型转换问题
✅ **高效性**：大文件要采样，避免内存溢出，控制执行时间
✅ **可读性**：变量命名清晰，关键步骤有注释
✅ **输出友好**：stdout 输出关键指标摘要，不打印大表
✅ **文件管理**：所有生成文件保存到 GENERATED_DIR

**可用的便捷函数**：
- load_data(filename, **kwargs) - 读取 CSV/Excel/JSON/SQLite
- load_pdf(filename, max_pages=30) - 读取 PDF，返回包含 tables 字段的 dict
- extract_table_to_csv(filename, page_num=None, table_index=0, output_name=None) - 从 PDF 提取表格并保存 CSV
- list_sqlite_tables(filename) - 列出 SQLite 表名
- plt 已配置中文字体，savefig 到 GENERATED_DIR

**分析重点**：
{focus_str}

**代码必须放在 <python_code_block> 标签内**
"""

        user_prompt = f"""用户需求：{query}

执行模式：{mode}
输出目标：{output_type}

数据文件上下文：
{file_block}

请编写完整的 Python 分析代码，要求：
1. 读取并理解数据结构
2. 进行数据质量检查（缺失值、异常值）
3. 执行核心分析逻辑（统计、趋势、相关性等）
4. 生成 2-3 个最能说明问题的可视化图表
5. 输出关键发现和业务洞察摘要

代码："""

        response = self.llm_invoke(system_prompt, user_prompt)

        # 提取代码
        code = self._extract_python_code(response)

        self.context.set_data("generated_code", code)
        self.context.set_data("code_generation_prompt", user_prompt)

        return {
            "code": code,
            "code_length": len(code),
            "extracted_from_llm": True
        }

    def _extract_python_code(self, text: str) -> str:
        """从 LLM 输出中提取 Python 代码"""
        # 优先匹配 <python_code_block> 标签
        code_blocks = re.findall(
            r"<python_code_block>\n?(.*?)</python_code_block>",
            text,
            re.DOTALL
        )
        if code_blocks:
            return code_blocks[0].strip()

        # 其次匹配 ```python 代码块
        fenced = re.findall(
            r"```(?:python|py)?\n(.*?)```",
            text,
            re.DOTALL | re.IGNORECASE
        )
        if fenced:
            return fenced[-1].strip()

        # 兜底：尝试找出看起来像代码的部分
        lines = text.split('\n')
        code_lines = []
        in_code = False
        for line in lines:
            if any(line.strip().startswith(kw) for kw in ['import ', 'from ', 'df = ', 'plt.']):
                in_code = True
            if in_code:
                code_lines.append(line)

        return '\n'.join(code_lines).strip() if code_lines else text


# ============================================================================
# 4. ✅ Reviewer Agent - 代码审查员
# ============================================================================

class ReviewerAgent(BaseAgent):
    """代码审查专家 - 静态检查，发现问题，自动修复"""

    def __init__(self, context: AgentContext):
        super().__init__(AgentRole.REVIEWER, context)

    async def execute(self, input_data: Dict[str, Any]) -> Dict[str, Any]:
        code = input_data.get("code", "")
        user_id = self.context.user_id

        # 第一轮：静态检查
        issues = self._static_check(code)

        # 第二轮：试运行，捕获错误
        trial_result = execute_code(code, user_id=user_id)
        trial_success = trial_result.get("success", False)

        if trial_success:
            return {
                "review_passed": True,
                "issues_found": issues,
                "code_verified": True,
                "trial_stdout": trial_result.get("stdout", "")[:500],
                "final_code": code,
                "message": "✅ 代码通过审查并试运行成功"
            }

        # 如果失败，尝试自动修复
        self.context.log_execution(
            self.role,
            "code_needs_fix",
            "warning",
            f"试运行失败，开始自动修复: {trial_result.get('stderr', '')[:100]}"
        )

        fixed_code = await self._fix_code(code, trial_result)

        # 验证修复后的代码
        final_result = execute_code(fixed_code, user_id=user_id)
        final_success = final_result.get("success", False)

        return {
            "review_passed": final_success,
            "issues_found": issues,
            "code_verified": final_success,
            "trial_stdout": final_result.get("stdout", "")[:500],
            "trial_stderr": final_result.get("stderr", "")[:500],
            "final_code": fixed_code,
            "code_modified": code != fixed_code,
            "message": "✅ 代码修复并验证成功" if final_success else "❌ 代码修复失败"
        }

    def _static_check(self, code: str) -> List[Dict]:
        """静态代码检查"""
        issues = []

        # 检查 1: 是否有危险的 import
        dangerous_imports = ['os.system', 'subprocess', 'eval', 'exec', 'requests']
        for imp in dangerous_imports:
            if imp in code:
                issues.append({
                    "severity": "high",
                    "type": "dangerous_import",
                    "description": f"检测到潜在危险调用: {imp}"
                })

        # 检查 2: 是否正确使用 GENERATED_DIR
        if 'GENERATED_DIR' in code and 'os.path.join(GENERATED_DIR' not in code:
            issues.append({
                "severity": "medium",
                "type": "path_issue",
                "description": "GENERATED_DIR 使用方式可能不正确，建议用 os.path.join(GENERATED_DIR, filename)"
            })

        # 检查 3: 是否有 print(df) 大表输出
        if 'print(df)' in code or 'print(data)' in code:
            issues.append({
                "severity": "low",
                "type": "output_issue",
                "description": "避免直接 print(df)，大表会撑爆输出缓冲区"
            })

        return issues

    async def _fix_code(self, broken_code: str, error_result: Dict) -> str:
        """使用 LLM 自动修复代码"""
        stderr = error_result.get("stderr", "")
        stdout = error_result.get("stdout", "")

        system_prompt = """你是 Python 调试专家。请修复有问题的数据分析代码。

修复原则：
1. 最小化修改，只修复错误部分
2. 保持原有的分析逻辑和意图
3. 优先使用 pandas、numpy、matplotlib 等已安装库
4. 如果缺失依赖，改用其他方法实现相同功能
5. 修复后输出完整代码，放在 <python_code_block> 标签内
"""

        user_prompt = f"""错误信息:
STDERR:
{stderr[:1500]}

STDOUT:
{stdout[:1000]}

有问题的代码:
```python
{broken_code}
```

请修复代码并输出完整的可执行版本。"""

        response = self.llm_invoke(system_prompt, user_prompt)

        # 提取修复后的代码
        code_blocks = re.findall(
            r"<python_code_block>\n?(.*?)</python_code_block>",
            response,
            re.DOTALL
        )
        if code_blocks:
            return code_blocks[0].strip()

        fenced = re.findall(
            r"```(?:python|py)?\n(.*?)```",
            response,
            re.DOTALL | re.IGNORECASE
        )
        if fenced:
            return fenced[-1].strip()

        # 兜底返回原代码
        return broken_code


# ============================================================================
# 5. 📊 Analyst Agent - 数据分析师
# ============================================================================

class AnalystAgent(BaseAgent):
    """数据分析师 - 执行分析，提取深度洞察"""

    def __init__(self, context: AgentContext):
        super().__init__(AgentRole.ANALYST, context)

    async def execute(self, input_data: Dict[str, Any]) -> Dict[str, Any]:
        code = input_data.get("code", "")
        execution_result = input_data.get("execution_result", {})
        query = self.context.original_query

        stdout = execution_result.get("stdout", "")
        generated_files = execution_result.get("generated_files", [])

        system_prompt = """你是一位拥有 10 年经验的资深数据分析师。请基于代码执行结果提取深度业务洞察。

洞察要求：
1. 🎯 核心发现：最关键的 3-5 个结论
2. 📈 趋势分析：识别增长/下降/周期规律
3. ⚠️  异常检测：指出数据中的异常点或问题
4. 🔗 相关性：发现变量之间的关系
5. 💡 业务建议：基于分析给出可执行的建议
6. ❓ 待验证：指出需要进一步分析的方向

输出结构化的 JSON：
{
    "executive_summary": "执行摘要（2-3句话）",
    "key_findings": [
        {"finding": "发现1", "evidence": "数据支撑", "impact": "业务影响"},
        {"finding": "发现2", "...": "..."}
    ],
    "trends": ["趋势1", "趋势2"],
    "anomalies": ["异常点1", "异常点2"],
    "correlations": ["相关性发现"],
    "recommendations": ["建议1", "建议2"],
    "further_research": ["待验证方向"]
}
"""

        user_prompt = f"""分析任务：{query}

代码执行输出：
{stdout[:3000]}

生成的文件：{generated_files}

请提取深度业务洞察。"""

        response = self.llm_invoke(system_prompt, user_prompt, json_mode=True)

        try:
            insights = json.loads(response)
        except json.JSONDecodeError:
            insights = {
                "executive_summary": "分析完成，详见生成的文件和图表。",
                "key_findings": [],
                "trends": [],
                "anomalies": [],
                "recommendations": []
            }

        self.context.set_data("analysis_insights", insights)

        return {
            "insights": insights,
            "generated_files": generated_files,
            "analysis_complete": True
        }


# ============================================================================
# 6. 📈 Visualizer Agent - 可视化专家
# ============================================================================

class VisualizerAgent(BaseAgent):
    """可视化专家 - 优化图表，增强表现力"""

    def __init__(self, context: AgentContext):
        super().__init__(AgentRole.VISUALIZER, context)

    async def execute(self, input_data: Dict[str, Any]) -> Dict[str, Any]:
        insights = self.context.get_data("analysis_insights", {})
        generated_files = input_data.get("generated_files", [])

        # 检查已生成的图表
        plot_files = [f for f in generated_files if f.endswith('.png')]

        # 生成图表优化建议（供报告生成时使用）
        visualization_advice = self._generate_visualization_advice(insights)

        self.context.set_data("visualization_advice", visualization_advice)

        return {
            "existing_plots": plot_files,
            "plot_count": len(plot_files),
            "visualization_advice": visualization_advice,
            "message": f"已生成 {len(plot_files)} 个图表"
        }

    def _generate_visualization_advice(self, insights: Dict) -> List[Dict]:
        """生成可视化建议"""
        advice = []

        # 基于洞察生成建议
        if insights.get("trends"):
            advice.append({
                "chart_type": "line",
                "purpose": "展示时间趋势变化",
                "application": insights["trends"][0] if insights["trends"] else ""
            })

        if insights.get("key_findings"):
            advice.append({
                "chart_type": "bar",
                "purpose": "对比关键指标",
                "application": "核心发现对比展示"
            })

        return advice


# ============================================================================
# 7. 📝 Reporter Agent - 报告撰写人
# ============================================================================

class ReporterAgent(BaseAgent):
    """报告撰写人 - 整合所有结果，生成高质量最终报告"""

    def __init__(self, context: AgentContext):
        super().__init__(AgentRole.REPORTER, context)

    async def execute(self, input_data: Dict[str, Any]) -> Dict[str, Any]:
        query = self.context.original_query
        insights = self.context.get_data("analysis_insights", {})
        plan = self.context.get_data("execution_plan", {})
        downloaded_files = self.context.get_data("downloaded_files", [])
        generated_files = input_data.get("generated_files", [])
        execution_result = input_data.get("execution_result", {})

        system_prompt = """你是一位专业的商业智能报告撰写专家。请整合所有分析结果，生成高质量的最终报告。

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
- 增长/下降趋势
- 周期性规律

## ⚠️  异常与警示
- 异常数据点
- 需要关注的问题

## 💡 业务建议
- 可执行的建议
- 下一步行动方向

## 📎 附录
- 生成的文件列表
- 数据来源说明

要求：
1. 语言专业、精炼、有洞察力
2. 使用 Emoji 增强可读性
3. 重点突出，避免堆砌信息
4. 每个结论都要有数据支撑
5. 给出具体、可执行的建议
"""

        # 构建报告上下文
        context_parts = [
            f"用户需求：{query}",
            f"任务摘要：{plan.get('task_summary', query)}",
            f"\n下载的数据文件：{json.dumps(downloaded_files, ensure_ascii=False)}",
            f"\n生成的分析文件：{generated_files}",
            f"\n代码执行输出：\n{execution_result.get('stdout', '')[:2000]}",
            f"\n深度洞察：\n{json.dumps(insights, ensure_ascii=False, indent=2)}"
        ]

        user_prompt = "\n".join(context_parts) + "\n\n请生成最终的分析报告。"

        final_report = self.llm_invoke(system_prompt, user_prompt)

        self.context.set_data("final_report", final_report)

        return {
            "report": final_report,
            "report_length": len(final_report),
            "generated_files": generated_files,
            "downloaded_files": downloaded_files,
            "completion_status": "success"
        }


# ============================================================================
# Agent 工厂
# ============================================================================

AGENT_CLASSES = {
    AgentRole.PLANNER: PlannerAgent,
    AgentRole.RESEARCHER: ResearcherAgent,
    AgentRole.CODER: CoderAgent,
    AgentRole.REVIEWER: ReviewerAgent,
    AgentRole.ANALYST: AnalystAgent,
    AgentRole.VISUALIZER: VisualizerAgent,
    AgentRole.REPORTER: ReporterAgent,
}


def create_agent(role: AgentRole, context: AgentContext) -> BaseAgent:
    """创建智能体实例"""
    agent_class = AGENT_CLASSES.get(role)
    if not agent_class:
        raise ValueError(f"未知的智能体角色: {role}")
    return agent_class(context)
