"""
Workspace ReAct Agent — 替代固定代码生成→执行→修复流水线

核心设计：
  Thought → Action → Observation → Thought → ... (循环)

可用 Action：
  - preview_file:   预览文件结构（先看数据再决定策略）
  - generate_code:  生成 Python 分析代码
  - execute_code:   执行当前代码（沙箱运行）
  - generate_report: 基于执行结果生成最终报告
  - finish:         任务完成

LLM 通过 Observation 看到完整执行结果（stdout/stderr/文件/图表），
自主决定下一步动作，而非被固定流程束缚。
"""
import json
import logging
import os
import re
import time
from typing import Dict, List, Any, Optional, Callable

from langchain_core.messages import SystemMessage, HumanMessage

from agents.llm_setup import get_llm
from services.code_sandbox import execute_code as sandbox_execute

logger = logging.getLogger(__name__)

# ─────────────────────────────────────────────
# 配置
# ─────────────────────────────────────────────
MAX_REACT_ITERATIONS = 8
MAX_CODE_GENERATIONS = 3


# ─────────────────────────────────────────────
# 工具函数
# ─────────────────────────────────────────────

def _preview_file(upload_dir: str, filename: str) -> Dict[str, Any]:
    """预览文件结构"""
    try:
        import pandas as pd
        fpath = os.path.join(upload_dir, filename)
        if not os.path.exists(fpath):
            return {"status": "error", "error": f"文件不存在: {filename}"}

        ext = os.path.splitext(filename)[1].lower()
        if ext in (".csv",):
            df = pd.read_csv(fpath, nrows=10)
            return {
                "status": "success",
                "filename": filename,
                "type": "csv",
                "shape": list(df.shape),
                "columns": [{"name": str(c), "dtype": str(df[c].dtype)} for c in df.columns],
                "sample_rows": df.head(5).to_dict(orient="records"),
            }
        elif ext in (".xlsx", ".xls"):
            df = pd.read_excel(fpath, nrows=10)
            return {
                "status": "success",
                "filename": filename,
                "type": "excel",
                "shape": list(df.shape),
                "columns": [{"name": str(c), "dtype": str(df[c].dtype)} for c in df.columns],
                "sample_rows": df.head(5).to_dict(orient="records"),
            }
        elif ext in (".json",):
            df = pd.read_json(fpath, nrows=10)
            return {
                "status": "success",
                "filename": filename,
                "type": "json",
                "shape": list(df.shape),
                "columns": [{"name": str(c), "dtype": str(df[c].dtype)} for c in df.columns],
                "sample_rows": df.head(5).to_dict(orient="records"),
            }
        else:
            return {"status": "success", "filename": filename, "type": ext or "unknown",
                    "message": f"文件类型 {ext}，请在代码中用 load_data('{filename}') 读取"}
    except Exception as e:
        return {"status": "error", "error": str(e)}


def _extract_python_code(text: str) -> str:
    """从 LLM 输出中提取 Python 代码"""
    # 优先匹配 <python_code_block>
    blocks = re.findall(r"<python_code_block>\n?(.*?)</python_code_block>", text, re.DOTALL)
    if blocks:
        return blocks[-1].strip()
    # 其次匹配 ```python
    fenced = re.findall(r"```(?:python|py)?\n(.*?)```", text, re.DOTALL | re.IGNORECASE)
    if fenced:
        return fenced[-1].strip()
    return ""


def _remove_code_blocks(text: str) -> str:
    """移除代码块，保留自然语言"""
    text = re.sub(r"<python_code_block>.*?\n?</python_code_block>", "", text, flags=re.DOTALL)
    text = re.sub(r"```(?:python|py)?\n.*?```", "", text, flags=re.DOTALL | re.IGNORECASE)
    return text.strip()


# ─────────────────────────────────────────────
# ReAct 输出解析
# ─────────────────────────────────────────────

def _parse_react_output(text: str) -> Optional[Dict[str, str]]:
    """
    解析 ReAct 输出：Thought / Action / Action Input

    支持格式：
      Thought: ...
      Action: generate_code
      Action Input: {"purpose": "分析销售趋势"}
    """
    thought = ""
    action = ""
    action_input = ""

    thought_match = re.search(r'Thought:\s*(.*?)(?=\nAction:|$)', text, re.DOTALL | re.IGNORECASE)
    if thought_match:
        thought = thought_match.group(1).strip()

    action_match = re.search(r'Action:\s*(\w+)', text, re.IGNORECASE)
    if action_match:
        action = action_match.group(1).strip().lower()

    ai_match = re.search(
        r'Action Input:\s*(?:```(?:json)?\s*)?(.*?)\s*(?:```|$)',
        text,
        re.DOTALL | re.IGNORECASE
    )
    if ai_match:
        action_input = ai_match.group(1).strip()
        # 提取完整 JSON
        start = action_input.find('{')
        if start >= 0:
            brace_count = 0
            end = -1
            for i, char in enumerate(action_input[start:]):
                if char == '{':
                    brace_count += 1
                elif char == '}':
                    brace_count -= 1
                    if brace_count == 0:
                        end = start + i
                        break
            if end >= 0:
                action_input = action_input[start:end+1]

    if not action:
        return None

    return {"thought": thought, "action": action, "action_input": action_input}


# ─────────────────────────────────────────────
# Workspace ReAct Agent
# ─────────────────────────────────────────────

class WorkspaceReActAgent:
    """
    Workspace 模式的 ReAct Agent

    替代原有的固定流水线：
      旧: 一次生成代码 → 执行 → 最多修复3次
      新: ReAct 循环，LLM 每轮看到 Observation 后自主决策
    """

    def __init__(
        self,
        user_id: int,
        upload_dir: str,
        generated_dir: str,
        status_callback: Optional[Callable] = None,
    ):
        self.user_id = user_id
        self.upload_dir = upload_dir
        self.generated_dir = generated_dir
        self.status_callback = status_callback or (lambda x: None)
        self.llm = get_llm()

        # 执行状态
        self.current_code = ""
        self.last_exec_result: Dict[str, Any] = {}
        self.generated_files: List[str] = []
        self.react_trace: List[Dict[str, Any]] = []
        self.report_content = ""

    def _emit_status(self, stage: str, message: str):
        self.status_callback({"stage": stage, "message": message})

    def _build_system_prompt(
        self,
        query: str,
        selected_files: List[str],
        file_block: str,
        schema_block: str,
        rag_context: str,
        mode: str,
        output_type: str,
        memory_block: str = "",
        initial_code: str = "",
    ) -> str:
        """构建 ReAct 系统提示词"""

        mode_instruction = """
- 当前模式：智能数据分析（analysis）
  * 只读分析，不要修改上传的原始文件。
  * 重点输出数据概览、质量问题、关键趋势、相关性、异常点和业务洞察。
""" if mode == "analysis" \
        else """
- 当前模式：智能数据编辑（transform）
  * 目标是清洗、合并、过滤、派生字段或重塑用户数据。
  * 必须把处理后的结果保存到 GENERATED_DIR，例如 result.csv。
"""

        output_instruction = {
            "auto": "根据任务自动选择报告、图表、表格或文件输出。",
            "report": "优先生成结构化 Markdown 报告；如有必要再附图表。",
            "chart": "必须至少保存 1 张关键 PNG 图表到 GENERATED_DIR。",
            "table": "必须保存 1 个结果 CSV 到 GENERATED_DIR。",
            "file": "必须生成可下载文件（CSV/PNG/JSON/Markdown 均可）。",
        }.get(output_type, "auto")

        initial_code_block = ""
        if initial_code:
            initial_code_block = f"""
## 已生成的初始代码（供参考，可直接执行或修改）
```python
{initial_code[:2000]}
```
如果你认为这段代码可以直接执行，可以直接调用 execute_code。
如果你认为需要修改，调用 generate_code 重新生成。
"""

        return f"""你是一位精通 Python 数据分析的数据科学家，正在驱动一个自动化数据工作台。

## 任务配置
{mode_instruction}
- 输出目标：{output_type} — {output_instruction}

## 可用工具（每次只能选择一个）

1. **preview_file** — 预览文件结构和样本数据
   Action Input: {{"filename": "data.csv"}}
   返回：文件类型、列名、数据类型、前5行样本
   使用时机：用户上传了文件但你还不了解数据结构时，先用这个工具查看

2. **generate_code** — 生成 Python 分析代码
   Action Input: {{"purpose": "分析销售趋势", "requirements": "需要折线图"}}
   注意：生成的代码会被保存，但不会立即执行。你需要在下一轮调用 execute_code。
   代码必须放在 <python_code_block> 标签内。

3. **execute_code** — 执行当前已生成的代码
   Action Input: {{}}
   返回：执行成功/失败、stdout、stderr、生成的文件列表、图表列表
   使用时机：generate_code 之后，需要看到执行结果

4. **finish** — 任务完成
   Action Input: {{"summary": "任务完成，生成了 trend.png 和 report"}}
   使用时机：所有分析完成，结果已就绪

## 数据文件上下文
{file_block}

## 文件读取方式
{schema_block}

## 工作区上下文
{memory_block}

## 知识库检索
{rag_context or '未命中额外知识库内容。'}

{initial_code_block}

## 强制规则
1. 如果用户上传了文件但你不了解结构，**先调用 preview_file**
2. generate_code 时，代码必须完整可执行，包含必要 import
3. 所有生成文件保存到 `GENERATED_DIR`，禁止硬编码绝对路径
4. 表格用 `load_data(filename)`，PDF 用 `load_pdf(filename)`
5. stdout 只输出关键摘要，不要 print 大表
6. 图表最多 3 张，先聚合/采样再绘图，figsize 不超过 (10,6)，dpi 不超过 120
7. 服务器资源有限（4核4G）：禁止并行、禁止网络请求
8. 最终报告必须图文自洽，提到"图1/图2"时必须解释该图结论

## 输出格式要求（严格遵循）

每轮必须按以下格式输出：

Thought: 你的思考过程...（分析需求、选择工具、看到错误后如何修正等）
Action: 工具名称
Action Input: 工具参数 JSON

**重要规则：**
- 不要编造 Observation，Observation 由系统自动填充
- 如果代码执行失败，请在 Thought 中分析原因，然后重新 generate_code
- 如果连续失败，尝试简化分析目标（例如只做基础统计而不画图）
- 最大循环 {MAX_REACT_ITERATIONS} 轮，请高效利用每一轮
- 如果 execute_code 成功且结果合理，应调用 finish
"""

    async def run(
        self,
        query: str,
        selected_files: List[str],
        file_block: str,
        schema_block: str,
        rag_context: str = "",
        mode: str = "analysis",
        output_type: str = "auto",
        memory_block: str = "",
        initial_code: str = "",
        ):
        """执行 Workspace ReAct 循环
        Returns:
            {
                "success": bool,
                "final_report": str,
                "generated_files": List[str],
                "code": str,
                "stdout": str,
                "stderr": str,
                "react_trace": List[Dict],
                "execution_time": float,
            }
        """
        start_time = time.time()

        # 预置初始代码（如果提供了）
        if initial_code:
            self.current_code = initial_code

        system_prompt = self._build_system_prompt(
            query=query,
            selected_files=selected_files,
            file_block=file_block,
            schema_block=schema_block,
            rag_context=rag_context,
            mode=mode,
            output_type=output_type,
            memory_block=memory_block,
            initial_code=initial_code,
        )

        messages = [
            SystemMessage(content=system_prompt),
            HumanMessage(content=f"用户请求: {query}\n已选文件: {selected_files}\n\n请开始分析。")
        ]

        code_generations = 0

        for iteration in range(1, MAX_REACT_ITERATIONS + 1):
            logger.info(f"  [WorkspaceReAct] ========== 第 {iteration}/{MAX_REACT_ITERATIONS} 轮 ==========")

            # ── 1. LLM 生成 Thought + Action ──
            resp = self.llm.invoke(messages)
            raw_text = resp.content if hasattr(resp, 'content') else str(resp)

            # ── 2. 解析输出 ──
            parsed = _parse_react_output(raw_text)
            if not parsed:
                # 兜底：尝试直接提取代码
                code = _extract_python_code(raw_text)
                if code:
                    self.current_code = code
                    # 直接执行
                    self._emit_status("execute", "⚡ 正在执行分析代码...")
                    self.last_exec_result = sandbox_execute(code, user_id=self.user_id)
                    self._update_generated_files()
                    self.react_trace.append({
                        "iteration": iteration,
                        "thought": "[直接提取代码执行]",
                        "action": "execute_code",
                        "observation": self._summarize_observation(),
                    })
                    continue
                else:
                    self.react_trace.append({
                        "iteration": iteration,
                        "thought": "[无法解析 ReAct 输出]",
                        "action": "unknown",
                        "raw": raw_text[:300],
                    })
                    break

            thought = parsed["thought"]
            action = parsed["action"]
            action_input_str = parsed["action_input"]

            logger.info(f"  [WorkspaceReAct] Thought: {thought[:120]}...")
            logger.info(f"  [WorkspaceReAct] Action: {action}")

            # 推送 thought 到前端（ReAct 思考过程）
            self._emit_status("react_thought", thought)

            # ── 3. 执行 Action ──
            observation: Dict[str, Any] = {}

            if action == "finish":
                # ── 任务完成 ──
                try:
                    finish_data = json.loads(action_input_str) if action_input_str else {}
                except:
                    finish_data = {}

                self.react_trace.append({
                    "iteration": iteration,
                    "thought": thought,
                    "action": action,
                    "action_input": finish_data,
                    "observation": {"status": "finished"},
                })
                self._emit_status("execute", "✅ 代码执行完成")
                logger.info(f"  [WorkspaceReAct] ✅ finish 调用，任务完成")
                break

            elif action == "preview_file":
                # ── 预览文件 ──
                try:
                    params = json.loads(action_input_str) if action_input_str else {}
                except:
                    params = {}
                filename = params.get("filename", "")
                if filename:
                    self._emit_status("understand", f"📖 正在预览文件 {filename}...")
                    observation = _preview_file(self.upload_dir, filename)
                else:
                    observation = {"status": "error", "error": "缺少 filename 参数"}

            elif action == "generate_code":
                # ── 生成代码 ──
                code_generations += 1
                if code_generations > MAX_CODE_GENERATIONS:
                    observation = {"status": "error", "error": f"代码生成次数已达上限 {MAX_CODE_GENERATIONS}"}
                else:
                    self._emit_status("understand", "💻 正在生成分析代码...")
                    # 从 raw_text 中提取代码
                    code = _extract_python_code(raw_text)
                    if code:
                        self.current_code = code
                        observation = {
                            "status": "success",
                            "code_length": len(code),
                            "message": "代码已生成，请在下一轮调用 execute_code 执行",
                        }
                    else:
                        observation = {"status": "error", "error": "未在输出中找到 <python_code_block> 包裹的代码"}

            elif action == "execute_code":
                # ── 执行代码 ──
                if not self.current_code:
                    observation = {"status": "error", "error": "还没有生成代码，请先调用 generate_code"}
                else:
                    self._emit_status("execute", "⚡ 正在执行分析代码...")
                    self.last_exec_result = sandbox_execute(self.current_code, user_id=self.user_id)
                    self._update_generated_files()
                    observation = self._summarize_observation()

                    if observation["status"] == "success":
                        self._emit_status("execute", "✅ 代码执行成功")
                    else:
                        self._emit_status("execute", f"⚠️ 执行失败: {observation.get('error', '未知错误')[:80]}")

            else:
                observation = {
                    "status": "error",
                    "error": f"未知工具: {action}。可用: preview_file, generate_code, execute_code, finish"
                }

            # ── 4. 记录轨迹 ──
            self.react_trace.append({
                "iteration": iteration,
                "thought": thought,
                "action": action,
                "action_input": action_input_str,
                "observation": observation,
            })

            # ── 5. Observation 注入下一轮 ──
            obs_text = f"Observation: {json.dumps(observation, ensure_ascii=False, default=str)}"
            messages.append(HumanMessage(content=f"{raw_text}\n\n{obs_text}"))

            logger.info(f"  [WorkspaceReAct] Observation: {str(observation)[:200]}...")

        else:
            # 达到最大轮数
            logger.warning(f"  [WorkspaceReAct] ⚠️ 达到最大循环次数 {MAX_REACT_ITERATIONS}")

        # ── 组装最终结果 ──
        exec_success = self.last_exec_result.get("success", False) if self.last_exec_result else False
        execution_time = round(time.time() - start_time, 2)

        # 收集 plots（base64 图片数据）
        plots = self.last_exec_result.get("plots", []) if self.last_exec_result else []

        return {
            "success": exec_success,
            "generated_files": self.generated_files,
            "plots": plots,
            "code": self.current_code,
            "stdout": self.last_exec_result.get("stdout", "") if self.last_exec_result else "",
            "stderr": self.last_exec_result.get("stderr", "") if self.last_exec_result else "",
            "react_trace": self.react_trace,
            "execution_time": execution_time,
        }

    def _update_generated_files(self):
        """更新已生成文件列表"""
        if self.last_exec_result:
            files = self.last_exec_result.get("generated_files", [])
            self.generated_files = list(dict.fromkeys(self.generated_files + files))

    def _summarize_observation(self) -> Dict[str, Any]:
        """将执行结果转为 Observation"""
        if not self.last_exec_result:
            return {"status": "error", "error": "没有执行结果"}

        success = self.last_exec_result.get("success", False)
        stdout = self.last_exec_result.get("stdout", "")
        stderr = self.last_exec_result.get("stderr", "")
        plots = self.last_exec_result.get("plots", [])
        files = self.last_exec_result.get("generated_files", [])

        return {
            "status": "success" if success else "error",
            "stdout_preview": stdout[:800] if stdout else "",
            "stderr_preview": stderr[:500] if stderr else "",
            "plots_generated": len(plots),
            "plot_names": [os.path.basename(p) for p in plots],
            "files_generated": len(files),
            "file_names": [os.path.basename(f) for f in files],
            "error": stderr[:300] if not success and stderr else None,
        }

    async def _generate_report(self, query: str, context: str) -> str:
        """基于执行结果生成报告"""
        stdout = self.last_exec_result.get("stdout", "") if self.last_exec_result else ""
        files = self.generated_files

        prompt = f"""你是专业的商业智能报告撰写专家。请基于以下分析结果生成高质量的 Markdown 报告。

用户请求：{query}

分析上下文：{context}

代码执行输出：
{stdout[:2000]}

生成的文件：{files}

报告要求：
1. 语言专业、精炼、有洞察力
2. 使用 Emoji 增强可读性
3. 重点突出，避免堆砌信息
4. 每个结论都要有数据支撑
5. 给出具体、可执行的建议
6. 如果生成了图表，在报告中引用并解释"""

        try:
            resp = self.llm.invoke([
                {"role": "system", "content": "你是专业的商业智能报告撰写专家。"},
                {"role": "user", "content": prompt},
            ])
            return resp.content if hasattr(resp, 'content') else str(resp)
        except Exception as e:
            logger.warning(f"  [WorkspaceReAct] 报告生成失败: {e}")
            return f"## 分析结果\n\n{stdout[:1500]}"
