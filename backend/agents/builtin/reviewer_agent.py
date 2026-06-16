"""
Reviewer Agent - 代码审查员
负责检查代码质量，发现问题，自动修复
"""
import json
import re
from typing import Dict, Any

from agents.core import (
    BaseAgent,
    AgentRole,
    AgentCapability,
    register_agent
)
from services.code_sandbox import execute_code


@register_agent(AgentRole.REVIEWER)
class ReviewerAgent(BaseAgent):
    """
    代码审查员

    职责：
    - 静态代码检查（语法、安全、最佳实践）
    - 试运行代码验证正确性
    - 自动修复发现的问题
    - 确保代码质量符合标准
    """

    role = AgentRole.REVIEWER
    description = "审查并优化代码"
    max_retries = 3
    timeout_seconds = 180

    def _register_capabilities(self) -> None:
        self.add_capability(AgentCapability(
            name="static_analysis",
            description="静态代码分析，发现潜在问题"
        ))
        self.add_capability(AgentCapability(
            name="auto_fix",
            description="自动修复代码中的错误"
        ))

    async def execute(self, input_data: Dict[str, Any]) -> Dict[str, Any]:
        code = input_data.get("code", "")

        # 1. 静态检查
        issues = self._static_check(code)

        # 2. 试运行代码
        self.context.log_execution(
            self.role, "dry_run", "running",
            "正在试运行代码..."
        )

        trial_result = execute_code(code, user_id=self.context.user_id)
        success = trial_result.get("success", False)

        if success:
            return {
                "success": True,
                "summary": "代码审查通过，试运行成功",
                "final_code": code,
                "issues_found": issues,
                "code_modified": False
            }

        # 3. 如果失败，尝试自动修复
        self.context.log_execution(
            self.role, "auto_fix", "running",
            f"发现问题，正在自动修复..."
        )

        fixed_code = await self._try_fix_code(
            code,
            trial_result.get("stderr", ""),
            trial_result.get("stdout", "")
        )

        # 验证修复后的代码
        verify_result = execute_code(fixed_code, user_id=self.context.user_id)

        if verify_result.get("success", False):
            return {
                "success": True,
                "summary": "代码已自动修复并验证通过",
                "final_code": fixed_code,
                "issues_found": issues + ["自动修复了执行错误"],
                "code_modified": True
            }

        # 多次尝试修复都失败，返回最后结果
        return {
            "success": False,  # 仍然成功完成审查任务，只是代码有问题
            "summary": "代码审查发现问题，自动修复后仍有错误，建议人工干预",
            "final_code": fixed_code,
            "issues_found": issues,
            "code_modified": code != fixed_code,
            "last_error": verify_result.get("stderr", "")
        }

    def _static_check(self, code: str) -> list:
        """静态代码检查"""
        issues = []

        # 检查危险的 import
        dangerous_imports = ['subprocess', 'os.system', 'eval', 'exec']
        for imp in dangerous_imports:
            if imp in code:
                issues.append(f"警告：检测到潜在危险的调用 '{imp}'")

        # 检查是否正确使用 GENERATED_DIR
        if 'GENERATED_DIR' in code and 'os.path.join(GENERATED_DIR' not in code:
            issues.append("警告：GENERATED_DIR 建议使用 os.path.join 构建路径")

        # 检查大表输出
        if 'print(df)' in code or 'print(data)' in code:
            issues.append("建议：避免直接 print 整个 DataFrame，可能导致输出过大")

        return issues

    async def _try_fix_code(self, broken_code: str, stderr: str, stdout: str) -> str:
        """使用 LLM 自动修复代码"""
        system_prompt = """你是 Python 调试专家。请修复有问题的数据分析代码。

修复原则：
1. 最小化修改，只修复错误，不改变原有逻辑
2. 保持代码风格一致
3. 不要改变原有分析意图
4. 确保所有生成文件保存到 GENERATED_DIR
5. 修复后输出完整代码，放在 ```python``` 代码块中"""

        user_prompt = f"""错误信息：
STDERR:
{stderr[:2000]}

STDOUT:
{stdout[:1000]}

有问题的代码：
```python
{broken_code}
```

请输出修复后的完整代码。"""

        response = self._llm_invoke(system_prompt, user_prompt)

        # 提取修复后的代码
        code_blocks = re.findall(
            r"```python\n(.*?)```",
            response,
            re.DOTALL | re.IGNORECASE
        )

        if code_blocks:
            return code_blocks[-1].strip()

        # 兜底：使用原代码
        return broken_code
