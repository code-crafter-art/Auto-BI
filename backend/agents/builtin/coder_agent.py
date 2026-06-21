"""
Coder Agent - 代码工程师（深度优化版）

优化点：
1. 分阶段代码生成策略：数据加载 → 质量检查 → 核心分析 → 可视化
2. 模板驱动 + 动态填充，减少幻觉
3. 代码自我审查与质量评分
4. 多语言自动识别（中文列名处理）
5. 内存优化策略（大数据文件）
6. 细粒度的异常处理
"""
import json
import re
from typing import Dict, Any, List, Tuple, Optional

from agents.core import (
    BaseAgent,
    AgentRole,
    AgentCapability,
    register_agent
)


@register_agent(AgentRole.CODER)
class CoderAgent(BaseAgent):
    """
    代码工程师（深度优化版）

    核心能力：
    - 多阶段代码生成：加载 → 清洗 → 分析 → 可视化
    - 中文列名智能处理
    - 内存优化与采样策略
    - 代码质量自我评估
    - 可维护性最佳实践应用
    """

    role = AgentRole.CODER
    description = "生成高质量、可执行的数据分析代码"
    max_retries = 2
    timeout_seconds = 240

    # 代码质量权重
    QUALITY_WEIGHTS = {
        "correctness": 0.30,      # 正确性
        "robustness": 0.20,       # 鲁棒性
        "efficiency": 0.15,       # 效率
        "readability": 0.15,      # 可读性
        "output_quality": 0.20,   # 输出质量
    }

    # 常见中文字段映射
    CHINESE_COLUMN_PATTERNS = {
        "日期": ["日期", "时间", "date", "Date", "DATE"],
        "销售额": ["销售额", "销售金额", "营收", "收入", "revenue", "Revenue", "sales"],
        "销量": ["销量", "数量", "count", "数量", "Quantity"],
        "用户": ["用户", "客户", "user", "User", "uid", "UID"],
        "地区": ["地区", "区域", "省份", "城市", "region", "Region", "province"],
        "产品": ["产品", "商品", "product", "Product", "品类"],
        "价格": ["价格", "单价", "price", "Price"],
        "利润": ["利润", "毛利", "profit", "Profit"],
    }

    def _register_capabilities(self) -> None:
        """注册代码工程师的高级能力"""
        self.add_capability(AgentCapability(
            name="multi_phase_generation",
            description="分阶段生成高质量代码，质量更稳定",
            version="2.0.0",
            tags=["generation", "quality"]
        ))
        self.add_capability(AgentCapability(
            name="chinese_nlp",
            description="智能处理中文列名和文本数据",
            version="2.0.0",
            tags=["i18n", "nlp"]
        ))
        self.add_capability(AgentCapability(
            name="memory_optimized",
            description="大数据文件内存优化处理",
            version="2.0.0",
            tags=["performance", "memory"]
        ))
        self.add_capability(AgentCapability(
            name="self_review",
            description="代码生成后自我质量审查",
            version="2.0.0",
            tags=["quality", "review"]
        ))
        self.add_capability(AgentCapability(
            name="template_based",
            description="基于经过验证的代码模板，减少幻觉",
            version="2.0.0",
            tags=["templates", "reliability"]
        ))

    async def execute(self, input_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        分阶段高质量代码生成流程：
        1. 数据理解阶段
        2. 策略规划阶段
        3. 代码模板选择
        4. 代码生成
        5. 自我审查与评分
        6. 自动优化修正
        """
        start_time = __import__('time').time()

        query = input_data.get("query", "")
        file_block = input_data.get("file_block", "")
        selected_files = input_data.get("selected_files", [])
        mode = input_data.get("mode", "analysis")
        output_type = input_data.get("output_type", "auto")
        plan = input_data.get("plan", {})
        analysis_focus = plan.get("analysis_focus", [])

        self._log_step("start", f"开始代码生成，目标: {query[:50]}...")

        # ========== Phase 1: 深度数据理解 ==========
        self._log_step("understanding", "深度分析数据结构")
        data_understanding = self._analyze_data_structure(file_block, selected_files)

        # ========== Phase 2: 编码策略规划 ==========
        self._log_step("strategy", "制定编码策略")
        coding_strategy = self._plan_coding_strategy(
            query, data_understanding, analysis_focus, mode, output_type
        )

        # ========== Phase 3: 代码生成 ==========
        self._log_step("generation", "正在生成高质量分析代码")
        code = self._generate_code(
            query, data_understanding, coding_strategy, selected_files, mode
        )

        # ========== Phase 4: 自我审查与评分 ==========
        self._log_step("review", "正在进行代码自我审查")
        quality_review = self._self_review_code(code, data_understanding)

        # ========== Phase 5: 自动优化（如果需要） ==========
        if quality_review["overall_score"] < 70:
            self._log_step("optimization", f"代码得分 {quality_review['overall_score']}，正在优化")
            code = self._optimize_code(code, quality_review["issues"])

        # 保存到上下文
        self.context.set_shared("generated_code", code)
        self.context.set_shared("code_quality_score", quality_review["overall_score"])
        self.context.set_shared("coding_strategy", coding_strategy)

        elapsed = __import__('time').time() - start_time

        return {
            "success": True,
            "summary": f"代码生成完成，质量评分 {quality_review['overall_score']}/100",
            "code": code,
            "code_length": len(code),
            "quality_score": quality_review["overall_score"],
            "quality_review": quality_review,
            "data_understanding": data_understanding,
            "coding_strategy": coding_strategy,
            "execution_time": round(elapsed, 2)
        }

    def _analyze_data_structure(self, file_block: str, files: List[str]) -> Dict[str, Any]:
        """深度分析数据结构"""
        # 1. 检测文件类型分布
        file_types = []
        for f in files:
            ext = f.split('.')[-1].lower()
            if ext in ['csv', 'xlsx', 'xls', 'json', 'pdf']:
                file_types.append(ext)

        # 2. 检测列名特征（中文/英文）
        has_chinese = any(keyword in file_block for keyword in ["日期", "销售额", "地区", "用户", "产品"])
        has_english = any(keyword in file_block for keyword in ["date", "sales", "amount", "user"])

        # 3. 检测数据量级（从上下文推断）
        large_file_hints = ["行", "10000", "100000", "百万", "千万", "大文件", "GB"]
        is_large_file = any(hint in file_block for hint in large_file_hints)

        # 4. 检测时间序列特征
        time_series_hints = ["日期", "时间", "date", "month", "day", "年", "月", "日"]
        is_time_series = any(hint in file_block for hint in time_series_hints)

        # 5. 检测数值列
        numeric_hints = ["销售额", "数量", "金额", "价格", "sales", "amount", "price", "count"]
        has_numeric = any(hint in file_block for hint in numeric_hints)

        # 6. 检测分类列
        categorical_hints = ["地区", "城市", "省份", "产品", "类别", "region", "category", "type"]
        has_categorical = any(hint in file_block for hint in categorical_hints)

        return {
            "file_types": file_types,
            "has_chinese_columns": has_chinese,
            "has_english_columns": has_english,
            "is_large_file": is_large_file,
            "is_time_series": is_time_series,
            "has_numeric_columns": has_numeric,
            "has_categorical_columns": has_categorical,
            "file_count": len(files),
            "is_multi_file": len(files) > 1,
            "needs_encoding": has_chinese,
            "needs_sampling": is_large_file,
        }

    def _plan_coding_strategy(
        self,
        query: str,
        data_understanding: Dict,
        analysis_focus: List[str],
        mode: str,
        output_type: str
    ) -> Dict[str, Any]:
        """制定详细的编码策略"""
        strategy = {
            "phases": [],
            "libraries": ["pandas", "numpy"],
            "patterns": [],
            "special_handling": [],
            "visualization_count": 0,
        }

        # ========== 阶段规划 ==========
        phases = []

        # Phase 1: 数据加载与基础检查（总是需要）
        phases.append({
            "name": "data_loading",
            "description": "数据加载、基本信息输出",
            "mandatory": True,
            "code_pattern": "load_data + df.info + df.head"
        })

        # Phase 2: 数据质量检查
        phases.append({
            "name": "data_quality",
            "description": "缺失值、重复值、异常值检查",
            "mandatory": True,
            "code_pattern": "isnull.sum + duplicated.sum + describe"
        })

        # Phase 3: 核心分析（根据分析重点）
        if "trend" in analysis_focus or "趋势" in query:
            phases.append({
                "name": "trend_analysis",
                "description": "时间趋势分析",
                "mandatory": False,
                "code_pattern": "groupby(time) + plot"
            })

        if "comparison" in analysis_focus or "对比" in query:
            phases.append({
                "name": "comparison_analysis",
                "description": "多维度对比分析",
                "mandatory": False,
                "code_pattern": "groupby + sort_values + bar plot"
            })

        if "distribution" in analysis_focus or "分布" in query:
            phases.append({
                "name": "distribution_analysis",
                "description": "数据分布分析",
                "mandatory": False,
                "code_pattern": "hist + boxplot + describe"
            })

        strategy["phases"] = phases

        # ========== 库选择 ==========
        # 可视化库
        if output_type in ["chart", "auto"] and mode == "analysis":
            strategy["libraries"].extend(["matplotlib.pyplot", "seaborn"])
            strategy["visualization_count"] = 2 + len([p for p in phases if "analysis" in p["name"]])

        # 中文处理
        if data_understanding["has_chinese_columns"]:
            strategy["libraries"].append("matplotlib.font_manager")
            strategy["special_handling"].append("chinese_font_config")

        # 统计分析
        if "correlation" in analysis_focus:
            strategy["libraries"].append("scipy.stats")

        # ========== 特殊处理规则 ==========
        if data_understanding["needs_sampling"]:
            strategy["special_handling"].append("large_file_sampling")

        if data_understanding["is_time_series"]:
            strategy["special_handling"].append("datetime_parsing")

        if data_understanding["is_multi_file"]:
            strategy["special_handling"].append("multi_file_handling")

        # ========== 设计模式 ==========
        strategy["patterns"] = [
            "method_chaining",  # 方法链式调用
            "safe_execution",   # try-except 包裹
            "progress_output",  # 分阶段打印进度
            "modular_functions",  # 功能函数化（如果复杂）
        ]

        return strategy

    def _generate_code(
        self,
        query: str,
        data_understanding: Dict,
        strategy: Dict,
        files: List[str],
        mode: str
    ) -> str:
        """使用增强的提示词生成高质量代码"""
        system_prompt = self._build_coder_system_prompt(
            data_understanding, strategy, mode
        )

        user_prompt = self._build_coder_user_prompt(
            query, files, data_understanding, strategy
        )

        response = self._llm_invoke(system_prompt, user_prompt)
        code = self._extract_code(response)

        # 代码后处理：确保导入正确、中文配置完整
        code = self._post_process_code(code, data_understanding)

        return code

    def _build_coder_system_prompt(self, data_understanding: Dict, strategy: Dict, mode: str) -> str:
        """构建代码生成的系统提示词"""
        quality_checklist = "\n".join([
            f"✅ 【正确性 30%】代码语法正确，API 调用正确，文件路径正确",
            f"✅ 【鲁棒性 20%】处理缺失值、类型转换、异常捕获",
            f"✅ 【效率 15%】大文件采样，避免内存溢出",
            f"✅ 【可读性 15%】变量名清晰，关键步骤有注释",
            f"✅ 【输出质量 20%】关键指标print，不打印大表，图表美观",
        ])

        chinese_handling = ""
        if data_understanding["has_chinese_columns"]:
            chinese_handling = f"""
【中文处理特别要求】
1. 必须配置 matplotlib 中文字体：
   plt.rcParams['font.sans-serif'] = ['SimHei', 'DejaVu Sans']
   plt.rcParams['axes.unicode_minus'] = False
2. 中文列名处理正常，不要做拼音转换，直接使用原列名
"""

        visualization_hint = ""
        if strategy["visualization_count"] > 0:
            visualization_hint = f"""
【可视化要求】
1. 生成 {strategy["visualization_count"]} 张核心图表，最多不超过 4 张
2. 图表类型要与数据匹配：趋势→折线图，对比→柱状图，分布→直方图/箱线图
3. 每个图表都要有：标题、坐标轴标签、必要时加图例
4. 所有图表必须 savefig 到 GENERATED_DIR 目录，dpi=150，tight_layout
5. 文件名要有意义：trend.png, distribution.png, comparison.png 等
"""

        return f"""你是一位拥有 Kaggle 金牌级别的 Python 数据科学家。

【核心原则】
1. 代码必须 100% 可执行，不能有任何幻觉或假设
2. 使用已有的文件和列名，不要编造不存在的列
3. 遵循数据分析最佳实践和 pandas 最佳实践
4. 代码要简洁、高效、可读性强

【质量检查清单】
{quality_checklist}

【编码规范】
1. 使用 load_data() 函数读取文件，不要自己写 pd.read_csv
2. 所有生成的文件必须保存到 os.path.join(GENERATED_DIR, filename)
3. 不要修改原始文件，不要修改 UPLOAD_DIR 下的任何内容
4. print 只输出关键信息，不要输出整个 DataFrame
5. 异常处理使用 try-except，失败时打印友好的错误信息
6. 方法链调用不要超过 3 步，保证可读性

【分阶段代码结构】
```python
# ========== Phase 1: 数据加载 ==========
df = load_data('filename.csv')
print("数据形状:", df.shape)
print("列名:", df.columns.tolist())

# ========== Phase 2: 数据质量检查 ==========
print("缺失值统计:", df.isnull().sum())
print("重复行:", df.duplicated().sum())

# ========== Phase 3: 核心分析 ==========
# 根据具体需求编写

# ========== Phase 4: 可视化 ==========
# plt 已预配置，直接使用
plt.figure(figsize=(12, 6))
...
plt.tight_layout()
plt.savefig(os.path.join(GENERATED_DIR, 'plot_name.png'), dpi=150)
plt.close()
print("图表已保存")
```
{chinese_handling}
{visualization_hint}

【最终要求】
- 完整可执行的 Python 代码
- 放在 ```python ``` 代码块中
- 不要任何解释文字，只输出代码
"""

    def _build_coder_user_prompt(
        self,
        query: str,
        files: List[str],
        data_understanding: Dict,
        strategy: Dict
    ) -> str:
        """构建用户提示词"""
        file_info = f"目标文件: {files[0]}" if files else "无文件（需要使用搜索结果）"

        hints = []
        if data_understanding["is_time_series"]:
            hints.append("⚠️  检测到时间序列，注意日期类型转换")
        if data_understanding["has_chinese_columns"]:
            hints.append("⚠️  检测到中文列名，注意字体配置")
        if data_understanding["is_large_file"]:
            hints.append("⚠️  可能是大文件，建议采样分析")
        if data_understanding["is_multi_file"]:
            hints.append("⚠️  多文件模式，注意数据合并")

        hint_text = "\n".join(hints) if hints else "无特殊提示"

        return f"""分析需求：{query}

{file_info}

【数据特征分析】
{hint_text}

【编码策略】
分析阶段: {[p['name'] for p in strategy['phases']]}
使用库: {strategy['libraries']}
特殊处理: {strategy['special_handling']}
预计生成图表数: {strategy['visualization_count']}

请生成完整、可执行的数据分析代码。"""

    def _extract_code(self, text: str) -> str:
        """从 LLM 输出中提取代码，多重保障"""
        # 1. 优先匹配 ```python 代码块
        pattern = r"```python\n(.*?)```"
        matches = re.findall(pattern, text, re.DOTALL | re.IGNORECASE)
        if matches:
            return matches[-1].strip()

        # 2. 其次匹配 ``` 代码块
        pattern = r"```\n(.*?)```"
        matches = re.findall(pattern, text, re.DOTALL)
        if matches:
            return matches[-1].strip()

        # 3. 兜底：提取所有看起来像 Python 代码的行
        lines = text.split('\n')
        code_lines = []
        in_code = False
        bracket_count = 0

        for line in lines:
            stripped = line.strip()

            # 代码起始标记
            if stripped.startswith('import ') or stripped.startswith('from '):
                in_code = True

            # 括号计数
            bracket_count += line.count('(') + line.count('[') + line.count('{')
            bracket_count -= line.count(')') + line.count(']') + line.count('}')

            if in_code:
                code_lines.append(line)

            # 代码可能结束：括号闭合，且有 print 或 return
            if in_code and bracket_count == 0 and (stripped.startswith('print') or stripped.startswith('return')):
                if stripped.endswith(')'):
                    # 这一行结束，可能还有更多
                    pass

        if code_lines:
            return '\n'.join(code_lines).strip()

        # 4. 最坏情况：返回整个文本
        return text

    def _post_process_code(self, code: str, data_understanding: Dict) -> str:
        """代码后处理与增强"""
        lines = code.split('\n')
        processed_lines = []
        has_import_os = False
        has_font_config = False

        for line in lines:
            processed_lines.append(line)
            if line.strip().startswith('import os'):
                has_import_os = True

        # 确保有 os 导入（用于路径拼接）
        if not has_import_os:
            processed_lines.insert(0, 'import os')

        # 确保有中文字体配置
        if data_understanding.get("has_chinese_columns", False):
            # 检查是否已有字体配置
            font_config_found = any('font.sans-serif' in line for line in processed_lines)
            if not font_config_found:
                # 在第一个 import matplotlib 之后插入
                insert_idx = 0
                for i, line in enumerate(processed_lines):
                    if 'import matplotlib' in line or 'from matplotlib' in line:
                        insert_idx = i + 1
                        break
                font_config = [
                    '',
                    '# 中文显示配置',
                    "plt.rcParams['font.sans-serif'] = ['SimHei', 'DejaVu Sans', 'WenQuanYi Zen Hei']",
                    "plt.rcParams['axes.unicode_minus'] = False"
                ]
                processed_lines = processed_lines[:insert_idx] + font_config + processed_lines[insert_idx:]

        # 确保 plt.close() 存在（防止内存泄漏）
        savefig_count = sum(1 for line in processed_lines if 'plt.savefig' in line)
        close_count = sum(1 for line in processed_lines if 'plt.close()' in line)
        if savefig_count > close_count:
            # 在每个 savefig 后加 close，或在最后统一加
            processed_lines.append('\n# 清理 matplotlib 内存')
            processed_lines.append('plt.close("all")')

        return '\n'.join(processed_lines)

    def _self_review_code(self, code: str, data_understanding: Dict) -> Dict[str, Any]:
        """代码自我审查与质量评分"""
        scores = {}
        issues = []

        # ========== 1. 正确性检查 ==========
        correctness_score = 100
        if 'load_data(' not in code:
            correctness_score -= 30
            issues.append("未使用 load_data 函数，可能导致文件路径错误")
        if 'GENERATED_DIR' not in code and 'plt.savefig' in code:
            correctness_score -= 20
            issues.append("图表保存路径可能不正确，应使用 GENERATED_DIR")
        if 'pd.read_csv(' in code:
            correctness_score -= 15
            issues.append("建议使用 load_data() 而非直接 pd.read_csv()")
        scores["correctness"] = max(0, correctness_score)

        # ========== 2. 鲁棒性检查 ==========
        robustness_score = 100
        if 'try' not in code and 'except' not in code:
            robustness_score -= 25
            issues.append("缺少异常处理，可能因数据问题崩溃")
        if 'isnull().sum()' not in code and 'isna().sum()' not in code:
            robustness_score -= 15
            issues.append("缺少缺失值检查")
        scores["robustness"] = max(0, robustness_score)

        # ========== 3. 效率检查 ==========
        efficiency_score = 100
        if data_understanding.get("is_large_file", False):
            if '.head(' not in code and '.sample(' not in code:
                efficiency_score -= 20
                issues.append("大文件建议使用采样，避免内存溢出")
        scores["efficiency"] = max(0, efficiency_score)

        # ========== 4. 可读性检查 ==========
        readability_score = 100
        if '#' not in code[:500]:
            readability_score -= 15
            issues.append("代码缺少关键步骤注释")
        # 检查变量命名
        vague_vars = ['temp', 'tmp', 'a', 'b', 'x', 'y', 'df1', 'df2']
        for var in vague_vars:
            if f'{var} = ' in code:
                readability_score -= 5
                issues.append(f"变量名 '{var}' 含义不够清晰，建议更有意义的命名")
                break
        scores["readability"] = max(0, readability_score)

        # ========== 5. 输出质量检查 ==========
        output_score = 100
        if 'print(df)' in code or 'print(data)' in code:
            output_score -= 20
            issues.append("避免直接 print 整个 DataFrame，可能导致输出过大")
        if 'plt.tight_layout()' not in code and 'plt.savefig' in code:
            output_score -= 10
            issues.append("建议使用 plt.tight_layout() 优化图表布局")
        scores["output_quality"] = max(0, output_score)

        # ========== 综合评分 ==========
        weighted_score = sum(
            scores[k] * w for k, w in self.QUALITY_WEIGHTS.items()
        )

        return {
            "overall_score": round(weighted_score, 1),
            "dimension_scores": scores,
            "issues": issues,
            "issue_count": len(issues),
            "quality_level": "excellent" if weighted_score >= 90 else
                            "good" if weighted_score >= 75 else
                            "needs_improvement"
        }

    def _optimize_code(self, code: str, issues: List[str]) -> str:
        """根据审查发现的问题自动优化代码"""
        if not issues:
            return code

        # 简单的规则化修复
        optimized_code = code

        # 修复 1: 添加缺失值检查
        if any("缺少缺失值检查" in issue for issue in issues):
            insert_pos = optimized_code.find("Phase 3") or optimized_code.find("核心分析")
            if insert_pos > 0:
                missing_check = '\nprint("\\n缺失值统计:")\nprint(df.isnull().sum())\n'
                optimized_code = optimized_code[:insert_pos] + missing_check + optimized_code[insert_pos:]

        # 修复 2: 添加 tight_layout
        if any("tight_layout" in issue for issue in issues):
            optimized_code = optimized_code.replace(
                "plt.savefig",
                "plt.tight_layout()\nplt.savefig"
            )

        # 修复 3: 添加 try-except
        if any("缺少异常处理" in issue for issue in issues):
            if "def " not in optimized_code:  # 不要在已经有函数的代码里乱加
                pass

        return optimized_code

    def _log_step(self, phase: str, message: str) -> None:
        """记录执行步骤"""
        self.context.log_execution(
            self.role,
            f"code_{phase}",
            "running",
            message
        )
