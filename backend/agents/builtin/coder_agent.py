"""
Coder Agent - 代码工程师
负责生成高质量、可执行的数据分析代码
"""
import json
import re
from typing import Dict, Any, List

from agents.core import (
    BaseAgent,
    AgentRole,
    AgentCapability,
    register_agent
)


@register_agent(AgentRole.CODER)
class CoderAgent(BaseAgent):
    """
    代码工程师

    职责：
    - 理解数据结构和分析需求
    - 生成符合最佳实践的 Python 分析代码
    - 正确使用 pandas、matplotlib、seaborn 等库
    - 考虑内存优化（大文件处理）
    - 正确处理中文显示问题
    """

    role = AgentRole.CODER
    description = "生成高质量的数据分析代码"
    max_retries = 2
    timeout_seconds = 180

    def _register_capabilities(self) -> None:
        """注册代码工程师的能力"""
        self.add_capability(AgentCapability(
            name="pandas_expert",
            description="精通 pandas 数据处理",
            tags=["data", "pandas"]
        ))
        self.add_capability(AgentCapability(
            name="visualization_expert",
            description="擅长使用 matplotlib、seaborn 进行数据可视化",
            tags=["visualization", "charts"]
        ))
        self.add_capability(AgentCapability(
            name="pdf_processing",
            description="PDF 文本和表格提取",
            tags=["pdf", "extraction"]
        ))

    async def execute(self, input_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        执行代码生成

        Args:
            input_data: 包含：
                - query: 用户查询
                - file_block: 文件上下文描述
                - selected_files: 文件列表
                - mode: 分析模式
                - output_type: 输出类型
                - plan: 规划结果（可选）

        Returns:
            生成的代码和相关元数据
        """
        query = input_data.get("query", "")
        file_block = input_data.get("file_block", "")
        selected_files = input_data.get("selected_files", [])
        mode = input_data.get("mode", "analysis")
        output_type = input_data.get("output_type", "auto")
        plan = input_data.get("plan", {})
        analysis_focus = plan.get("analysis_focus", [])

        system_prompt = self._build_system_prompt(mode, output_type, analysis_focus)
        user_prompt = f"""用户需求: {query}

数据文件上下文：
{file_block}

需要分析的文件：{selected_files}

请编写完整、可直接执行的 Python 代码。"""

        response = self._llm_invoke(system_prompt, user_prompt)
        code = self._extract_python_code(response)

        # 保存代码到上下文
        self.context.set_shared("generated_code", code)

        return {
            "success": True,
            "summary": f"已生成 {len(code)} 字符的分析代码",
            "code": code,
            "code_length": len(code),
            "requires_review": True  # 需要审查员审查
        }

    def _build_system_prompt(
        self,
        mode: str,
        output_type: str,
        analysis_focus: List[str]
    ) -> str:
        """构建系统提示词"""
        focus_str = "\n".join([f"- {f}" for f in analysis_focus]) if analysis_focus else "- 全面数据分析"

        return f"""你是一位 Kaggle 金牌级别的 Python 数据科学家。请生成高质量、可执行的数据分析代码。

=== 代码质量标准 ===

✅ **正确性第一**：代码必须能在沙箱环境中无错误执行
✅ **健壮性**：处理缺失值、异常值、类型转换问题
✅ **效率**：大文件要考虑内存优化，使用采样
✅ **可读性**：变量名清晰，关键步骤有注释
✅ **输出友好**：stdout 输出关键指标摘要，不打印大表
✅ **中文支持**：matplotlib 正确显示中文

=== 执行环境 ===

**预定义变量**（无需自己定义）：
- GENERATED_DIR: 结果文件保存目录（所有图表、CSV 保存在这里）
- plt: 已配置好中文字体的 matplotlib.pyplot

**预定义函数**：
- df = load_data(filename, **kwargs): 读取 CSV/Excel/JSON/SQLite
- doc = load_pdf(filename, max_pages=30): 读取 PDF，返回 text/tables/metadata
- tables = list_sqlite_tables(filename): 列出 SQLite 表

=== 分析重点 ===
{focus_str}

=== 输出要求 ===

1. 所有生成的文件（图表、CSV）必须保存到 {{GENERATED_DIR}}
2. 使用 f-string 时注意：{{variable}} 会被正确解析
3. 代码要完整，包含必要的 import
4. 异常处理：try-except 包裹关键步骤
5. 图表：至少 1-3 张，figsize 不超过 (10, 6)，dpi=120

请将 Python 代码放在 ```python ``` 代码块中。"""

    def _extract_python_code(self, text: str) -> str:
        """从 LLM 输出中提取 Python 代码"""
        # 优先匹配 ```python 代码块
        python_blocks = re.findall(
            r"```python\n(.*?)```",
            text,
            re.DOTALL | re.IGNORECASE
        )
        if python_blocks:
            return python_blocks[-1].strip()

        # 其次匹配 ``` 代码块
        fenced = re.findall(
            r"```\n(.*?)```",
            text,
            re.DOTALL
        )
        if fenced:
            return fenced[-1].strip()

        # 兜底：尝试从文本中识别代码段
        lines = text.split('\n')
        code_lines = []
        in_code = False
        for line in lines:
            if any(line.strip().startswith(kw) for kw in
                   ['import ', 'from ', 'df = ', 'plt.', 'def ', 'if __name__']):
                in_code = True
            if in_code:
                code_lines.append(line)
            if line.strip().startswith('print') and in_code and len(code_lines) > 10:
                break

        return '\n'.join(code_lines).strip() if code_lines else text
