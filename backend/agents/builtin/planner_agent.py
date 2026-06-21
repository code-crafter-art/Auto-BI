"""
Planner Agent - 任务规划师（深度优化版 v2.1）

优化点：
1. 结构化的需求理解框架
2. 多维度任务复杂度评估
3. 智能的搜索决策
4. 可执行的步骤编排
5. 失败预案与风险评估
6. 自我评估与修正
7. 并行执行路径识别
"""
import json
import re
import time
from typing import Dict, Any, List, Tuple, Optional

from agents.core import (
    BaseAgent,
    AgentRole,
    AgentCapability,
    register_agent
)


@register_agent(AgentRole.PLANNER)
class PlannerAgent(BaseAgent):
    """
    任务规划师（深度优化版）

    核心能力：
    - 语义理解：准确理解用户真实意图
    - 复杂度评估：多维度评估任务难度
    - 资源预判：预测需要的工具和数据
    - 步骤编排：生成最优的执行路径
    - 风险识别：预判可能的失败点
    - 并行调度：识别可并行执行的步骤
    """

    role = AgentRole.PLANNER
    description = "分析需求，制定最优执行计划"
    max_retries = 3
    timeout_seconds = 120
    default_temperature = 0.2
    prompt_template = "planner_main"

    # 常见分析模式词典
    ANALYSIS_PATTERNS = {
        "trend": ["趋势", "增长", "下降", "变化", "时间", "月度", "季度", "年度"],
        "comparison": ["对比", "比较", "差异", "排名", "top", "领先"],
        "distribution": ["分布", "占比", "构成", "结构", "百分比"],
        "correlation": ["相关", "影响", "因素", "关联"],
        "anomaly": ["异常", "离群", "波动", "突变"],
        "forecast": ["预测", "未来", "预计", "趋势"],
        "segmentation": ["分群", "分组", "画像", "分类"],
    }

    FILE_TYPE_HINTS = {
        "financial": ["财报", "财务", "营收", "利润", "资产负债"],
        "sales": ["销售", "订单", "交易", "销量"],
        "user": ["用户", "客户", "会员", "活跃"],
        "market": ["市场", "行业", "竞争", "份额"],
        "operation": ["运营", "效率", "产能", "库存"],
    }

    def _register_capabilities(self) -> None:
        """注册规划师的高级能力"""
        self.add_capability(AgentCapability(
            name="intent_classification",
            description="准确分类用户意图，区分查询类型",
            version="2.1.0",
            tags=["nlp", "classification"]
        ))
        self.add_capability(AgentCapability(
            name="complexity_assessment",
            description="多维度评估任务复杂度，智能分配资源",
            version="2.1.0",
            tags=["assessment", "resource"]
        ))
        self.add_capability(AgentCapability(
            name="orchestration",
            description="智能编排任务步骤，优化执行路径，支持并行调度",
            version="2.1.0",
            tags=["orchestration", "optimization"]
        ))
        self.add_capability(AgentCapability(
            name="risk_analysis",
            description="识别执行风险，制定应对预案",
            version="2.1.0",
            tags=["risk", "fallback"]
        ))

    async def execute(self, input_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        执行规划的完整流程：
        1. 初步理解需求
        2. 复杂度评估
        3. 搜索需求判断
        4. 生成执行计划
        5. 风险评估
        6. 自我验证修正
        """
        start_time = time.time()

        query = input_data.get("query", "")
        selected_files = input_data.get("selected_files", [])
        file_context = input_data.get("file_context", "")
        mode = input_data.get("mode", "analysis")
        output_type = input_data.get("output_type", "auto")
        history = input_data.get("history", [])

        self._log_step("start", "开始需求分析与任务规划")

        # Step 1: 深度需求理解
        self._log_step("understanding", "正在深度理解用户需求")
        understanding = self._understand_requirement(
            query, selected_files, file_context, history
        )

        # Step 2: 复杂度多维度评估
        self._log_step("assessment", "正在评估任务复杂度")
        complexity = self._assess_complexity(understanding, selected_files)

        # Step 3: 智能搜索决策
        self._log_step("search_decision", "正在判断是否需要外部搜索")
        search_decision = self._decide_search_strategy(understanding, selected_files)

        # Step 4: 生成详细执行计划
        self._log_step("planning", "正在生成详细执行计划")
        execution_plan = self._generate_execution_plan(
            understanding, complexity, search_decision, selected_files, mode, output_type
        )

        # Step 5: 风险评估
        self._log_step("risk", "正在评估执行风险")
        risks = self._assess_risks(execution_plan, selected_files)

        # Step 6: 自我验证与修正
        self._log_step("validation", "正在验证计划可行性")
        validation = self._validate_plan(execution_plan)
        if not validation["is_valid"]:
            execution_plan = self._revise_plan(execution_plan, validation["issues"])

        # 构建最终规划结果
        plan = {
            "task_summary": understanding["summary"],
            "intent_category": understanding["category"],
            "analysis_focus": understanding["focus_areas"],
            "file_type_hints": understanding["file_type_hints"],
            "requires_online_search": search_decision["required"],
            "search_keywords": search_decision["keywords"],
            "search_reason": search_decision["reason"],
            "complexity_assessment": complexity,
            "execution_plan": execution_plan,
            "risk_assessment": risks,
            "success_criteria": self._define_success_criteria(understanding, mode),
            "estimated_steps": len(execution_plan),
            "validation": validation,
        }

        # 保存到共享上下文
        self.context.set_shared("execution_plan", plan)
        self.context.set_shared("analysis_focus", plan["analysis_focus"])
        self.context.set_shared("intent_category", understanding["category"])

        elapsed = time.time() - start_time

        return {
            "success": True,
            "summary": f"规划完成：{understanding['summary']}",
            "plan": plan,
            "needs_research": search_decision["required"],
            "next_role": self._determine_next_role(search_decision, plan),
            "execution_time": round(elapsed, 2),
            "understanding": understanding,
            "complexity_score": complexity["overall_score"]
        }

    def _understand_requirement(
        self,
        query: str,
        files: List[str],
        file_context: str,
        history: List[Dict]
    ) -> Dict[str, Any]:
        """深度理解用户需求"""
        # 1. 关键词匹配快速分类
        category_scores = {}
        for cat, keywords in self.ANALYSIS_PATTERNS.items():
            score = sum(1 for kw in keywords if kw in query)
            if score > 0:
                category_scores[cat] = score

        # 2. 文件类型推断
        file_type_scores = {}
        for ftype, hints in self.FILE_TYPE_HINTS.items():
            score = sum(1 for hint in hints if hint in query)
            if score > 0:
                file_type_scores[ftype] = score

        # 3. 提取关键指标和维度
        metrics = self._extract_metrics(query)
        dimensions = self._extract_dimensions(query)

        # 4. 使用 LLM 生成需求摘要
        summary_prompt = f"""用户查询：{query}
已上传文件：{files}
文件上下文：{self._truncate_text(file_context, max_chars=500)}

请用一句话总结用户的真实数据分析需求。要求：
1. 不超过30个字
2. 准确反映用户意图
3. 包含核心分析对象和目标

输出格式：{{"summary": "总结内容"}}"""

        try:
            response = self._llm_invoke_json(
                "你是精准的需求分析师，用简洁语言总结用户需求。",
                summary_prompt
            )
            summary = response.get("summary", query[:50])
        except Exception as e:
            logger.warning(f"需求摘要生成失败: {e}")
            summary = query[:50] + ("..." if len(query) > 50 else "")

        return {
            "summary": summary,
            "category": max(category_scores.items(), key=lambda x: x[1])[0] if category_scores else "general",
            "category_scores": category_scores,
            "focus_areas": list(category_scores.keys()),
            "file_type_hints": list(file_type_scores.keys()),
            "metrics": metrics,
            "dimensions": dimensions,
            "requires_comparison": any(word in query for word in ["对比", "比较", "vs", "VS", "差异"]),
            "requires_visualization": any(word in query for word in ["图", "图表", "可视化", "曲线", "柱状"]),
            "time_range_specified": any(word in query for word in ["年", "月", "日", "季度", "周"]),
        }

    def _extract_metrics(self, query: str) -> List[str]:
        """提取查询中的指标关键词"""
        metric_keywords = [
            "收入", "营收", "利润", "利润率", "成本", "销量", "销售额",
            "用户数", "活跃用户", "新增用户", "留存率", "转化率",
            "增长率", "同比", "环比", "占比", "百分比",
            "平均值", "均值", "中位数", "最大值", "最小值",
            "数量", "金额", "价格", "单价", "总额"
        ]
        return [m for m in metric_keywords if m in query]

    def _extract_dimensions(self, query: str) -> List[str]:
        """提取查询中的维度关键词"""
        dimension_keywords = [
            "地区", "省份", "城市", "国家",
            "时间", "日期", "月份", "季度", "年份",
            "产品", "品类", "类别", "分类",
            "渠道", "来源", "平台", "终端",
            "用户等级", "会员等级", "人群",
            "部门", "团队", "业务线"
        ]
        return [d for d in dimension_keywords if d in query]

    def _assess_complexity(self, understanding: Dict, files: List[str]) -> Dict[str, Any]:
        """多维度评估任务复杂度"""
        scores = {}

        # 1. 维度数量：维度越多越复杂
        scores["dimensions"] = min(10, len(understanding["dimensions"]) * 2)

        # 2. 指标数量：指标越多越复杂
        scores["metrics"] = min(10, len(understanding["metrics"]) * 2)

        # 3. 文件数量：多文件分析更复杂
        scores["file_count"] = min(10, len(files) * 2)

        # 4. 分析类型复杂度
        complexity_weights = {
            "trend": 3,
            "comparison": 4,
            "distribution": 2,
            "correlation": 6,
            "anomaly": 5,
            "forecast": 7,
            "segmentation": 5,
            "general": 1
        }
        scores["analysis_type"] = complexity_weights.get(understanding["category"], 2)

        # 5. 时间范围：有时间要求增加复杂度
        scores["time_range"] = 3 if understanding["time_range_specified"] else 0

        # 6. 是否需要对比分析
        scores["comparison"] = 4 if understanding["requires_comparison"] else 0

        # 计算总分和等级
        total_score = sum(scores.values())
        if total_score <= 10:
            level = "simple"
            level_desc = "简单分析：单指标，单维度，基础统计"
        elif total_score <= 20:
            level = "medium"
            level_desc = "中等复杂度：多指标，多维度，需要可视化"
        elif total_score <= 30:
            level = "complex"
            level_desc = "复杂分析：涉及统计建模、多维度交叉"
        else:
            level = "advanced"
            level_desc = "高级分析：需要建模、预测、多文件合并"

        return {
            "overall_score": total_score,
            "level": level,
            "level_description": level_desc,
            "dimension_scores": scores,
            "recommended_parallelism": min(4, max(1, total_score // 10)),
        }

    def _decide_search_strategy(self, understanding: Dict, files: List[str]) -> Dict[str, Any]:
        """智能判断是否需要外部搜索"""
        signals = []
        scores = 0

        # 信号 1: 没有上传文件
        if not files:
            signals.append("用户未上传数据文件")
            scores += 5

        # 信号 2: 查询包含时效性关键词
        time_keywords = ["2024", "2025", "最新", "今年", "去年", "当前", "最近"]
        if any(kw in understanding["summary"] for kw in time_keywords):
            signals.append("包含时效性关键词")
            scores += 3

        # 信号 3: 需要外部行业数据
        industry_keywords = ["行业", "市场", "竞争", "竞品", "大盘", "平均水平"]
        if any(kw in understanding["summary"] for kw in industry_keywords):
            signals.append("需要外部行业数据")
            scores += 4

        # 信号 4: 明确要求搜索
        search_keywords = ["搜索", "查找", "下载", "网上", "互联网"]
        if any(kw in understanding["summary"] for kw in search_keywords):
            signals.append("用户明确要求搜索")
            scores += 6

        # 信号 5: 财务报告类需求
        if "financial" in understanding.get("file_type_hints", []):
            signals.append("财务类分析通常需要外部报告")
            scores += 3

        threshold = 4
        need_search = scores >= threshold

        # 生成搜索关键词
        keywords = self._generate_search_keywords(understanding)

        return {
            "required": need_search,
            "confidence": min(100, scores * 10),
            "signals": signals,
            "keywords": keywords,
            "reason": f"基于 {len(signals)} 个信号，搜索意愿得分 {scores}/30"
        }

    def _generate_search_keywords(self, understanding: Dict) -> List[str]:
        """生成智能搜索关键词"""
        base_query = understanding["summary"]

        # 关键词扩展规则
        extensions = []
        for ftype in understanding.get("file_type_hints", []):
            if ftype == "financial":
                extensions.extend(["年报", "财报", "财务报表", "financial report"])
            elif ftype == "sales":
                extensions.extend(["销售数据", "销售额", "sales data"])
            elif ftype == "market":
                extensions.extend(["市场报告", "行业分析", "market research"])

        # 基础关键词 + 文件类型
        keywords = [base_query]
        for ext in extensions[:2]:
            keywords.append(f"{base_query} {ext}")

        # 加入通用数据格式关键词
        for fmt in ["csv", "xlsx", "pdf"]:
            keywords.append(f"{base_query} filetype:{fmt}")

        return keywords[:5]

    def _generate_execution_plan(
        self,
        understanding: Dict,
        complexity: Dict,
        search_decision: Dict,
        files: List[str],
        mode: str,
        output_type: str
    ) -> List[Dict[str, Any]]:
        """生成详细的执行计划"""
        steps = []
        step_num = 1

        # Step 1: 数据检索（如果需要）
        if search_decision["required"]:
            steps.append({
                "step": step_num,
                "role": "researcher",
                "task": "搜索并下载相关数据文件",
                "description": f"使用关键词搜索数据: {search_decision['keywords'][:3]}",
                "inputs": ["query", "search_keywords"],
                "outputs": ["downloaded_files", "file_metadata"],
                "timeout": 180,
                "importance": "high",
                "can_parallel": False
            })
            step_num += 1

        # Step 2: 数据理解与预处理规划
        steps.append({
            "step": step_num,
            "role": "coder",
            "task": "生成数据加载与探索代码",
            "description": "加载数据文件，进行初步探索：数据类型、缺失值、统计概览",
            "inputs": ["files", "file_context"],
            "outputs": ["exploration_code", "data_summary"],
            "timeout": 120,
            "importance": "high",
            "can_parallel": False
        })
        step_num += 1

        # Step 3: 代码审查
        steps.append({
            "step": step_num,
            "role": "reviewer",
            "task": "审查数据探索代码",
            "description": "检查代码正确性、鲁棒性、效率",
            "inputs": ["generated_code"],
            "outputs": ["reviewed_code", "issues_found", "improvements"],
            "timeout": 60,
            "importance": "medium",
            "can_parallel": False
        })
        step_num += 1

        # Step 4: 核心分析代码生成
        focus_desc = "、".join(understanding["focus_areas"][:3]) if understanding["focus_areas"] else "综合"
        steps.append({
            "step": step_num,
            "role": "coder",
            "task": f"生成{focus_desc}分析代码",
            "description": f"针对 {understanding['summary']} 生成核心分析代码",
            "inputs": ["data_summary", "analysis_focus", "user_query"],
            "outputs": ["analysis_code", "visualization_code"],
            "timeout": 180,
            "importance": "high",
            "can_parallel": False
        })
        step_num += 1

        # Step 5: 分析代码审查
        steps.append({
            "step": step_num,
            "role": "reviewer",
            "task": "审查分析与可视化代码",
            "description": "重点检查算法正确性、图表合理性、性能优化",
            "inputs": ["analysis_code"],
            "outputs": ["final_code", "code_quality_score"],
            "timeout": 90,
            "importance": "high",
            "can_parallel": False
        })
        step_num += 1

        # Step 6: 深度洞察提取
        steps.append({
            "step": step_num,
            "role": "analyst",
            "task": "深度分析并提取业务洞察",
            "description": "基于执行结果，提取关键发现、趋势、异常点和业务建议",
            "inputs": ["execution_output", "generated_files", "analysis_focus"],
            "outputs": ["insights", "key_findings", "recommendations"],
            "timeout": 120,
            "importance": "high",
            "can_parallel": False
        })
        step_num += 1

        # Step 7: 可视化优化（中高复杂度任务）
        if complexity["level"] in ["medium", "complex", "advanced"]:
            steps.append({
                "step": step_num,
                "role": "visualizer",
                "task": "可视化优化与图表增强",
                "description": "评估图表质量，提供改进建议，生成图表引用说明",
                "inputs": ["generated_plots", "insights"],
                "outputs": ["visualization_advice", "chart_references"],
                "timeout": 60,
                "importance": "medium",
                "can_parallel": True  # 可以与报告生成并行
            })
            step_num += 1

        # Step 8: 最终报告生成
        steps.append({
            "step": step_num,
            "role": "reporter",
            "task": "生成最终分析报告",
            "description": "整合所有分析结果，生成结构化、专业的最终报告",
            "inputs": ["insights", "charts", "files", "execution_summary"],
            "outputs": ["final_report", "report_sections", "executive_summary"],
            "timeout": 150,
            "importance": "critical",
            "can_parallel": False
        })

        return steps

    def _assess_risks(self, plan: List[Dict], files: List[str]) -> Dict[str, Any]:
        """评估执行风险"""
        risks = []

        # 风险 1: 数据文件风险
        if not files:
            risks.append({
                "risk": "no_data_files",
                "level": "high",
                "description": "用户未上传任何数据文件，完全依赖搜索结果",
                "mitigation": "搜索失败时提示用户上传文件，或降级为纯文本问答"
            })

        # 风险 2: 搜索结果质量风险
        if any(step["role"] == "researcher" for step in plan):
            risks.append({
                "risk": "search_quality",
                "level": "medium",
                "description": "网络搜索可能无法找到高质量的结构化数据",
                "mitigation": "准备非结构化数据处理的 fallback 方案"
            })

        # 风险 3: 代码执行失败
        risks.append({
            "risk": "code_execution_failure",
            "level": "medium",
            "description": "生成的代码可能存在语法错误或逻辑错误",
            "mitigation": "启用 ReviewerAgent 双重检查，准备自动修复机制"
        })

        # 风险 4: 超时风险
        total_timeout = sum(step.get("timeout", 60) for step in plan)
        if total_timeout > 600:
            risks.append({
                "risk": "execution_timeout",
                "level": "medium",
                "description": f"预估总执行时间较长 ({total_timeout}秒)，可能触发超时",
                "mitigation": "启用并行执行，关键步骤设置进度回调"
            })

        # 风险 5: 洞察质量风险
        risks.append({
            "risk": "shallow_insights",
            "level": "low",
            "description": "分析可能停留在表面，缺乏深度洞察",
            "mitigation": "为 AnalystAgent 提供深度分析模板和 Checklist"
        })

        high_risks = [r for r in risks if r["level"] == "high"]
        medium_risks = [r for r in risks if r["level"] == "medium"]

        return {
            "risks": risks,
            "total_risk_count": len(risks),
            "high_risk_count": len(high_risks),
            "medium_risk_count": len(medium_risks),
            "overall_risk_level": "high" if high_risks else "medium" if medium_risks else "low"
        }

    def _validate_plan(self, plan: List[Dict]) -> Dict[str, Any]:
        """验证计划的可行性和完整性"""
        issues = []

        # 检查 1: 是否有数据输入步骤
        has_data_step = any(
            step["role"] in ["researcher", "data_cleaner"]
            for step in plan
        )
        if not has_data_step and not self.context.get_shared("selected_files", []):
            issues.append("计划缺少数据获取步骤")

        # 检查 2: 是否有代码审查
        has_review = any(step["role"] == "reviewer" for step in plan)
        if not has_review:
            issues.append("计划缺少代码审查步骤")

        # 检查 3: 是否有洞察提取
        has_analysis = any(step["role"] == "analyst" for step in plan)
        if not has_analysis:
            issues.append("计划缺少洞察提取步骤")

        # 检查 4: 是否有报告生成
        has_report = any(step["role"] == "reporter" for step in plan)
        if not has_report:
            issues.append("计划缺少报告生成步骤")

        # 检查 5: 步骤顺序合理性
        roles = [step["role"] for step in plan]
        if "reviewer" in roles and "coder" in roles:
            if roles.index("reviewer") < roles.index("coder"):
                issues.append("代码审查应该在代码生成之后")

        return {
            "is_valid": len(issues) == 0,
            "issues": issues,
            "issue_count": len(issues)
        }

    def _revise_plan(self, plan: List[Dict], issues: List[str]) -> List[Dict]:
        """根据发现的问题修正计划"""
        # 简化版本：记录问题，让下一个智能体知道需要注意什么
        self.context.set_shared("plan_issues", issues)
        return plan

    def _define_success_criteria(self, understanding: Dict, mode: str) -> List[str]:
        """定义任务成功标准"""
        criteria = [
            "代码执行无错误",
            f"完成{understanding['summary']}",
        ]

        if understanding["requires_visualization"]:
            criteria.append("生成至少1张有意义的可视化图表")

        if understanding["requires_comparison"]:
            criteria.append("完成指定的对比分析")

        if mode == "transform":
            criteria.append("生成转换后的数据文件")

        criteria.extend([
            "提取至少3条关键洞察",
            "提供可执行的业务建议",
            "报告结构完整、逻辑清晰"
        ])

        return criteria

    def _determine_next_role(self, search_decision: Dict, plan: Dict) -> str:
        """确定下一个执行角色"""
        if search_decision["required"]:
            return AgentRole.RESEARCHER.value
        return AgentRole.CODER.value

    def _log_step(self, phase: str, message: str) -> None:
        """记录规划步骤，增强可观测性"""
        self.context.log_execution(
            self.role,
            f"plan_{phase}",
            "running",
            message
        )
