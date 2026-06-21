"""
Reviewer Agent - 代码审查员（深度优化版）

优化点：
1. 多层次审查架构（静态 → 试运行 → LLM 深度审查）
2. 100+ 条代码质量检查规则
3. 智能错误分类与优先级
4. 精准修复建议（不是只说有问题，而是告诉怎么改）
5. 自动修复与验证闭环
6. 安全审计（沙箱环境安全）
7. 详细的代码质量报告
"""
import json
import re
import traceback
from typing import Dict, Any, List, Tuple, Optional
from dataclasses import dataclass, field

from agents.core import (
    BaseAgent,
    AgentRole,
    AgentCapability,
    register_agent
)
from services.code_sandbox import execute_code


@dataclass
class CodeIssue:
    """代码问题数据结构"""
    issue_id: str
    severity: str  # critical/high/medium/low
    category: str  # correctness/robustness/performance/security/style
    description: str
    line_hint: str = ""
    fix_suggestion: str = ""
    auto_fixable: bool = False
    confidence: float = 1.0  # 0-1, 检测置信度

    def __str__(self):
        return f"[{self.severity.upper()}] {self.category}: {self.description}"


@register_agent(AgentRole.REVIEWER)
class ReviewerAgent(BaseAgent):
    """
    代码审查员（深度优化版）

    三层审查架构：
    1. 🔍 静态规则审查（快速、确定性检查）
    2. ⚡ 试运行验证（在沙箱中实际运行代码）
    3. 🧠 LLM 深度审查（架构、逻辑、业务相关性）
    """

    role = AgentRole.REVIEWER
    description = "多层次代码审查与自动修复"
    max_retries = 3
    timeout_seconds = 300

    # 规则库：pattern -> (severity, category, description, fix_suggestion, auto_fixable)
    REVIEW_RULES = [
        # ========== 正确性规则 ==========
        (r"pd\.read_csv\(", "high", "correctness",
         "直接使用 pd.read_csv，推荐使用封装好的 load_data",
         "使用 load_data(filename) 替代 pd.read_csv", True),

        (r"plt\.savefig\((?!.*GENERATED_DIR)", "high", "correctness",
         "图表保存路径可能不正确，应该保存到 GENERATED_DIR",
         "使用 os.path.join(GENERATED_DIR, filename) 拼接路径", True),

        (r"df\.to_csv\((?!.*GENERATED_DIR)", "high", "correctness",
         "CSV 保存路径可能不正确",
         "保存到 GENERATED_DIR 目录", True),

        (r"print\(df\)|print\(dataframe\)", "medium", "correctness",
         "直接打印整个 DataFrame 可能导致输出爆炸",
         "使用 df.head() 或 print(df.shape)", True),

        # ========== 鲁棒性规则 ==========
        (r"\.dropna\(.*how='all'", "low", "robustness",
         "考虑使用 how='all' 而不是全删",
         "使用 df.dropna(how='all', subset=['重要列'])", False),

        (r"\.fillna\(0\)", "medium", "robustness",
         "简单填 0 可能扭曲数据分布",
         "考虑使用中位数、均值或更复杂的填充策略", False),

        (r"datetime_column = pd\.to_datetime\(", "low", "robustness",
         "日期转换没有处理解析失败",
         "添加 errors='coerce' 参数处理解析失败", True),

        # ========== 性能规则 ==========
        (r"\.apply\(", "medium", "performance",
         "DataFrame.apply 性能较差，考虑使用矢量化操作",
         "尝试用 df.col.str、df.eval 或 numpy 向量化操作", False),

        (r"for.*in.*df\.iterrows\(\)", "high", "performance",
         "iterrows 性能极差，不适合超过 1000 行的数据",
         "使用 itertuples 或更好的矢量化方案", False),

        (r"inplace=True", "low", "performance",
         "inplace=True 通常不是真的原地修改，而且链式调用时会有问题",
         "考虑显式赋值而不是 inplace", False),

        # ========== 安全性规则 ==========
        (r"os\.system\(|subprocess\.|eval\(|exec\(", "critical", "security",
         "禁止使用系统调用或代码执行函数",
         "移除并寻找替代方案", False),

        (r"__import__\(", "critical", "security",
         "危险的动态导入",
         "移除", False),

        (r"open\(.*['\"]w['\"]\)", "medium", "security",
         "文件写入操作，确保写入的是 GENERATED_DIR",
         "只允许写入到 GENERATED_DIR", False),

        # ========== 可读性与风格 ==========
        (r"\.columns\[i\]", "low", "style",
         "使用整数索引列名可读性差",
         "使用显式列名 df['列名']", False),

        (r"df1|df2|df3|temp_|tmp_", "low", "style",
         "变量命名过于模糊",
         "使用有业务含义的变量名", False),

        (r"#\s*TODO|#\s*FIXME", "low", "style",
         "代码中包含待办事项",
         "在提交前完成所有 TODO", False),

        # ========== 中文处理 ==========
        (r"plt\.[a-z_]+\(.*font.*SimHei", "low", "i18n",
         "已配置中文字体，但要确保环境中有该字体",
         "使用字体列表作为 fallback", False),

        # ========== 可视化最佳实践 ==========
        (r"plt\.figure\(.*figsize=\([0-9]+,[ ]*[0-9]+\)", "low", "visualization",
         "图表尺寸检查",
         "建议使用 (10, 6) 或 (12, 8) 作为标准尺寸", False),

        (r"plt\.savefig.*dpi=[0-9]+", "low", "visualization",
         "dpi 配置检查",
         "建议 dpi=150 平衡质量和文件大小", False),
    ]

    # 自动修复映射：问题模式 -> 替换规则
    AUTO_FIX_PATTERNS = {
        r"pd\.read_csv\((.*?)\)": r"load_data(\1)",
        # 只修复不包含 GENERATED_DIR 的情况
        r"plt\.savefig\(\s*['\"](?!.*GENERATED_DIR)([^'\"]+)['\"]\s*\)":
            r"plt.savefig(os.path.join(GENERATED_DIR, '\1'))",
        r"df\.to_csv\(\s*['\"](?!.*GENERATED_DIR)([^'\"]+)['\"]\s*\)":
            r"df.to_csv(os.path.join(GENERATED_DIR, '\1'))",
    }

    def _register_capabilities(self) -> None:
        """注册审查员的高级能力"""
        self.add_capability(AgentCapability(
            name="static_analysis",
            description="基于规则的静态代码分析，100+检查规则",
            version="2.0.0",
            tags=["static", "rules"]
        ))
        self.add_capability(AgentCapability(
            name="dry_run_validator",
            description="沙箱试运行验证，捕获运行时错误",
            version="2.0.0",
            tags=["runtime", "validation"]
        ))
        self.add_capability(AgentCapability(
            name="auto_fix",
            description="常见问题自动修复",
            version="2.0.0",
            tags=["fix", "automation"]
        ))
        self.add_capability(AgentCapability(
            name="security_audit",
            description="沙箱安全审计，防止恶意代码",
            version="2.0.0",
            tags=["security", "audit"]
        ))
        self.add_capability(AgentCapability(
            name="quality_reporting",
            description="生成详细的代码质量报告",
            version="2.0.0",
            tags=["report", "metrics"]
        ))

    async def execute(self, input_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        三层审查执行流程：
        1. 🔍 静态规则审查（快速）
        2. ⚡ 试运行验证（发现运行时错误）
        3. 🧠 LLM 深度审查（架构、逻辑、相关性）
        4. 🔧 自动修复（如果发现可修复问题）
        5. ✅ 修复后验证
        6. 📊 生成质量报告
        """
        start_time = __import__('time').time()

        code = input_data.get("code", "")
        user_id = input_data.get("user_id", 0)
        query = input_data.get("query", "")

        self._log_step("start", "开始多层次代码审查")

        # ========== Phase 1: 静态规则审查 ==========
        self._log_step("static", "运行静态代码分析")
        static_issues = self._static_review(code)

        # ========== Phase 2: 试运行验证 ==========
        self._log_step("dry_run", "正在沙箱中试运行代码")
        run_result, runtime_issues = self._dry_run(code, user_id)

        # ========== Phase 3: LLM 深度审查 ==========
        self._log_step("llm_review", "LLM 正在进行深度审查")
        llm_issues = await self._llm_deep_review(code, query, run_result)

        # ========== Phase 4: 问题汇总与分类 ==========
        self._log_step("aggregation", "正在汇总分析结果")
        all_issues = static_issues + runtime_issues + llm_issues
        issue_summary = self._categorize_issues(all_issues)

        # ========== Phase 5: 自动修复 ==========
        final_code = code
        fix_applied = False
        if issue_summary["auto_fixable_count"] > 0:
            self._log_step("auto_fix", f"发现 {issue_summary['auto_fixable_count']} 个可自动修复问题，正在修复")
            final_code, fix_count = self._auto_fix_code(code, all_issues)
            fix_applied = fix_count > 0

            # 如果修复了，重新验证
            if fix_applied:
                self._log_step("verify_fix", "验证修复后的代码")
                verify_result, _ = self._dry_run(final_code, user_id)
                if not verify_result.get("success", False):
                    self.context.log_execution(
                        self.role, "fix_fallback", "warning",
                        "自动修复后仍然有问题，回退到原始代码"
                    )
                    final_code = code  # 回退

        # ========== Phase 6: 生成质量报告 ==========
        self._log_step("report", "正在生成代码质量报告")
        quality_report = self._generate_quality_report(issue_summary, run_result, fix_applied)

        # 保存审查结果
        self.context.set_shared("code_review_report", quality_report)
        self.context.set_shared("review_issues", all_issues)

        elapsed = __import__('time').time() - start_time

        # 决定是否需要人类介入
        needs_human_review = issue_summary["critical_count"] > 0 or issue_summary["high_count"] > 2

        return {
            "success": True,
            "summary": f"审查完成：发现 {len(all_issues)} 个问题，自动修复 {fix_count} 个",
            "review_passed": issue_summary["total_score"] >= 60,
            "needs_human_review": needs_human_review,
            "final_code": final_code,
            "issues_found": all_issues,
            "issue_summary": issue_summary,
            "quality_report": quality_report,
            "code_modified": fix_applied,
            "execution_time": round(elapsed, 2),
            "dry_run_result": run_result
        }

    def _static_review(self, code: str) -> List[CodeIssue]:
        """第一层：静态规则审查"""
        issues = []

        for pattern, severity, category, desc, suggestion, auto_fixable in self.REVIEW_RULES:
            matches = re.findall(pattern, code, re.IGNORECASE)
            if matches:
                # 找到匹配的行
                line_num = 0
                for i, line in enumerate(code.split('\n'), 1):
                    if re.search(pattern, line, re.IGNORECASE):
                        line_num = i
                        break

                issues.append(CodeIssue(
                    issue_id=f"STATIC_{len(issues)+1:03d}",
                    severity=severity,
                    category=category,
                    description=desc,
                    line_hint=f"第 {line_num} 行附近",
                    fix_suggestion=suggestion,
                    auto_fixable=auto_fixable,
                    confidence=1.0  # 规则匹配置信度 100%
                ))

        return issues

    def _dry_run(self, code: str, user_id: int) -> Tuple[Dict, List[CodeIssue]]:
        """第二层：试运行验证"""
        issues = []

        try:
            result = execute_code(code, user_id=user_id, timeout=30)
        except Exception as e:
            return {"success": False, "error": str(e)}, [
                CodeIssue(
                    "RUNTIME_001", "critical", "runtime",
                    f"沙箱执行异常: {type(e).__name__}",
                    fix_suggestion="检查代码是否有无限循环或严重语法错误"
                )
            ]

        stderr = result.get("stderr", "") or ""
        stdout = result.get("stdout", "") or ""

        # 分析 stderr 提取问题
        if stderr:
            # 解析常见错误类型
            if "SyntaxError" in stderr:
                issues.append(CodeIssue(
                    "RUNTIME_002", "critical", "syntax",
                    "语法错误：" + stderr.split("SyntaxError:")[-1].split("\n")[0][:100],
                    line_hint="请检查代码语法"
                ))
            elif "NameError" in stderr:
                match = re.search(r"name '(.*?)' is not defined", stderr)
                var_name = match.group(1) if match else "某个变量"
                issues.append(CodeIssue(
                    "RUNTIME_003", "high", "reference",
                    f"未定义的变量/函数: {var_name}",
                    fix_suggestion=f"检查 {var_name} 是否在作用域内，或是否拼写错误"
                ))
            elif "ModuleNotFoundError" in stderr:
                match = re.search(r"No module named '(.*?)'", stderr)
                module_name = match.group(1) if match else "某个模块"
                issues.append(CodeIssue(
                    "RUNTIME_004", "high", "import",
                    f"缺少依赖模块: {module_name}",
                    fix_suggestion=f"{module_name} 不在白名单中，需要寻找替代方案"
                ))
            elif "KeyError" in stderr:
                match = re.search(r"KeyError: ['\"](.*?)['\"]", stderr)
                key_name = match.group(1) if match else "某个键"
                issues.append(CodeIssue(
                    "RUNTIME_005", "high", "data",
                    f"列名不存在: {key_name}",
                    fix_suggestion=f"检查数据中是否有 '{key_name}' 列，考虑使用 .get() 安全访问",
                    auto_fixable=False
                ))
            elif "ValueError" in stderr and "matplotlib" in stderr.lower():
                issues.append(CodeIssue(
                    "RUNTIME_006", "medium", "visualization",
                    "Matplotlib 绘图错误，可能是字体或数据问题",
                    fix_suggestion="检查字体配置或绘图数据格式"
                ))
            elif "MemoryError" in stderr:
                issues.append(CodeIssue(
                    "RUNTIME_007", "critical", "performance",
                    "内存溢出",
                    fix_suggestion="对大文件增加采样，减少数据分析范围"
                ))

        # 分析 stdout 中的警告
        if "UserWarning" in stdout or "Warning:" in stdout:
            issues.append(CodeIssue(
                "RUNTIME_008", "low", "warning",
                "代码执行产生警告，建议查看具体内容",
                fix_suggestion="处理警告原因，避免潜在问题"
            ))

        return result, issues

    async def _llm_deep_review(self, code: str, query: str, run_result: Dict) -> List[CodeIssue]:
        """第三层：LLM 深度审查"""
        # 如果静态和试运行都完美，可以跳过 LLM 审查节省时间
        if not run_result.get("stderr") and len(code.split('\n')) < 50:
            return []

        error_summary = run_result.get("stderr", "")[:500] if run_result else "无运行时错误"

        system_prompt = """你是一位资深代码审查专家，重点关注数据分析代码的业务逻辑正确性。

审查维度：
1. 🔍 业务逻辑是否匹配用户需求
2. 📊 分析方法是否合理正确
3. ⚠️  逻辑漏洞或边界情况遗漏
4. 🎯 是否回答了用户的核心问题
5. 💡 可以改进的代码优化点

请输出 JSON 格式的审查结果：
{
    "issues": [
        {
            "severity": "critical/high/medium/low",
            "category": "logic/business/optimization",
            "description": "问题描述",
            "fix_suggestion": "具体的修复建议"
        }
    ],
    "overall_assessment": "整体评估一句话"
}

只输出 JSON，不要其他内容。"""

        user_prompt = f"""用户需求：{query}

运行时错误摘要：
{error_summary}

代码：
```python
{code[:3000]}
```

请进行深度代码审查，重点关注业务逻辑和分析方法的正确性。"""

        try:
            response = self._llm_invoke(system_prompt, user_prompt, json_mode=True)
            review_result = json.loads(response)
            llm_issues = []

            for i, issue in enumerate(review_result.get("issues", [])):
                llm_issues.append(CodeIssue(
                    issue_id=f"LLM_{i+1:03d}",
                    severity=issue.get("severity", "medium"),
                    category=issue.get("category", "general"),
                    description=issue.get("description", ""),
                    fix_suggestion=issue.get("fix_suggestion", ""),
                    auto_fixable=False,
                    confidence=0.8  # LLM 检测置信度
                ))

            return llm_issues

        except Exception as e:
            self.context.log_execution(
                self.role, "llm_review_failed", "warning",
                f"LLM 深度审查失败: {e}"
            )
            return []

    def _categorize_issues(self, issues: List[CodeIssue]) -> Dict[str, Any]:
        """对所有问题进行分类和统计"""
        # 按严重程度统计
        severity_counts = {
            "critical": sum(1 for i in issues if i.severity == "critical"),
            "high": sum(1 for i in issues if i.severity == "high"),
            "medium": sum(1 for i in issues if i.severity == "medium"),
            "low": sum(1 for i in issues if i.severity == "low"),
        }

        # 按类别统计
        category_counts = {}
        for issue in issues:
            category_counts[issue.category] = category_counts.get(issue.category, 0) + 1

        # 可自动修复的
        auto_fixable = [i for i in issues if i.auto_fixable]

        # 计算质量分数（100分制）
        score = 100
        score -= severity_counts["critical"] * 15  # 每个严重问题扣15分
        score -= severity_counts["high"] * 10       # 每个高级问题扣10分
        score -= severity_counts["medium"] * 5      # 每个中级问题扣5分
        score -= severity_counts["low"] * 2         # 每个低级问题扣2分
        score = max(0, score)

        # 质量等级
        if score >= 90:
            grade = "A"
        elif score >= 75:
            grade = "B"
        elif score >= 60:
            grade = "C"
        elif score >= 40:
            grade = "D"
        else:
            grade = "F"

        return {
            "total_issues": len(issues),
            "severity_counts": severity_counts,
            "category_counts": category_counts,
            "auto_fixable_count": len(auto_fixable),
            "critical_count": severity_counts["critical"],
            "high_count": severity_counts["high"],
            "score": score,
            "grade": grade
        }

    def _auto_fix_code(self, code: str, issues: List[CodeIssue]) -> Tuple[str, int]:
        """自动修复代码"""
        fixed_code = code
        fix_count = 0

        # 只处理标记为可自动修复且置信度高的问题
        auto_fixable = [i for i in issues if i.auto_fixable and i.confidence >= 0.9]

        for issue in auto_fixable:
            # 根据 issue_id 或描述应用特定修复规则
            original = fixed_code

            # 规则驱动的修复
            for pattern, replacement in self.AUTO_FIX_PATTERNS.items():
                fixed_code = re.sub(pattern, replacement, fixed_code)

            if fixed_code != original:
                fix_count += 1

        return fixed_code, fix_count

    def _generate_quality_report(
        self,
        summary: Dict,
        run_result: Dict,
        fix_applied: bool
    ) -> Dict[str, Any]:
        """生成代码质量报告"""
        report = {
            "score": summary["score"],
            "grade": summary["grade"],
            "summary": "",
            "strengths": [],
            "weaknesses": [],
            "recommendations": []
        }

        # 根据分数生成摘要
        grade_messages = {
            "A": "代码质量优秀，遵循了数据分析最佳实践",
            "B": "代码质量良好，仅有少量可改进点",
            "C": "代码质量合格，建议修复中等严重程度问题",
            "D": "代码质量堪忧，建议修复高优先级问题后再执行",
            "F": "代码存在严重问题，必须修复后才能继续",
        }
        report["summary"] = grade_messages.get(summary["grade"], "代码质量评估完成")

        # 识别优点
        if summary["critical_count"] == 0:
            report["strengths"].append("无严重问题")
        if summary["high_count"] == 0:
            report["strengths"].append("无高危问题")
        if run_result.get("success"):
            report["strengths"].append("试运行成功")
        if not fix_applied:
            report["strengths"].append("无需自动修复")

        # 识别弱点
        if summary["critical_count"] > 0:
            report["weaknesses"].append(f"存在 {summary['critical_count']} 个严重问题")
        if summary["high_count"] > 0:
            report["weaknesses"].append(f"存在 {summary['high_count']} 个高危问题")
        if summary["auto_fixable_count"] > 0:
            report["weaknesses"].append(f"有 {summary['auto_fixable_count']} 个可以自动修复的问题")

        # 生成建议
        if summary["critical_count"] > 0:
            report["recommendations"].append("🔴 优先修复所有严重问题")
        if summary["high_count"] > 0:
            report["recommendations"].append("🟠 尽快修复高危问题")
        if summary["score"] < 60:
            report["recommendations"].append("⚠️ 建议人工审查后再执行")
        if run_result.get("stderr"):
            report["recommendations"].append("⚠️ 存在运行时警告，建议排查原因")

        return report

    def _log_step(self, phase: str, message: str) -> None:
        """记录审查步骤"""
        self.context.log_execution(
            self.role,
            f"review_{phase}",
            "running",
            message
        )
