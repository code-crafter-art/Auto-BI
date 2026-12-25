"""
Multi-Agent ReAct — 替代固定 7-Agent 流水线

核心设计：
  Thought → Action → Observation → Thought → ... (循环)

可用 Action（对应原 7 个 Agent 角色）：
  - plan:        任务规划（原 Planner）
  - search_web:  搜索并下载文件（原 Researcher）
  - generate_code: 生成 Python 代码（原 Coder）
  - review_code: 审查代码（原 Reviewer）
  - execute_code: 执行代码（原 Coder/Reviewer 的试运行）
  - analyze:     提取洞察（原 Analyst）
  - finish:      任务完成（原 Reporter）

LLM 根据 Observation 动态决定下一步调用哪个角色工具。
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
from services.web_file_searcher import get_web_file_searcher

logger = logging.getLogger(__name__)

MAX_REACT_ITERATIONS = 10
MAX_CODE_GENERATIONS = 3


def _extract_python_code(text: str) -> str:
    """提取 Python 代码"""
    blocks = re.findall(r"<python_code_block>\n?(.*?)</python_code_block>", text, re.DOTALL)
    if blocks:
        return blocks[-1].strip()
    fenced = re.findall(r"```(?:python|py)?\n(.*?)```", text, re.DOTALL | re.IGNORECASE)
    if fenced:
        return fenced[-1].strip()
    return ""


def _parse_react_output(text: str) -> Optional[Dict[str, str]]:
    """解析 ReAct 输出"""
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


class MultiAgentReAct:
    """多智能体 ReAct Agent — 替代固定 7-Agent 流水线"""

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

        self.current_code = ""
        self.last_exec_result: Dict[str, Any] = {}
        self.generated_files: List[str] = []
        self.react_trace: List[Dict[str, Any]] = []
        self.final_report = ""
        self.downloaded_files: List[Dict[str, Any]] = []

    def _emit(self, stage: str, message: str):
        self.status_callback({"stage": stage, "message": message})

    async def run(
        self,
        query: str,
        selected_files: List[str],
        file_block: str,
        mode: str = "analysis",
        output_type: str = "auto",
    ) -> Dict[str, Any]:
        """执行多智能体 ReAct 循环"""
        start_time = time.time()

        system_prompt = self._build_system_prompt(
            query=query,
            selected_files=selected_files,
            file_block=file_block,
            mode=mode,
            output_type=output_type,
        )

        messages = [
            SystemMessage(content=system_prompt),
            HumanMessage(content=f"用户请求: {query}\n已选文件: {selected_files}\n\n请开始分析。")
        ]

        code_generations = 0

        for iteration in range(1, MAX_REACT_ITERATIONS + 1):
            logger.info(f"  [MultiAgentReAct] ========== 第 {iteration}/{MAX_REACT_ITERATIONS} 轮 ==========")

            # LLM 生成 Thought + Action
            resp = self.llm.invoke(messages)
            raw_text = resp.content if hasattr(resp, 'content') else str(resp)

            parsed = _parse_react_output(raw_text)
            if not parsed:
                # 兜底：直接提取代码执行
                code = _extract_python_code(raw_text)
                if code:
                    self.current_code = code
                    self._emit("execute", "⚡ 正在执行代码...")
                    self.last_exec_result = sandbox_execute(code, user_id=self.user_id)
                    self._update_files()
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
                    })
                    break

            thought = parsed["thought"]
            action = parsed["action"]
            action_input_str = parsed["action_input"]

            logger.info(f"  [MultiAgentReAct] Thought: {thought[:120]}...")
            logger.info(f"  [MultiAgentReAct] Action: {action}")
            self._emit("react_thought", thought)

            # 执行 Action
            observation: Dict[str, Any] = {}

            if action == "finish":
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
                self._emit("report", "📝 分析完成！")
                logger.info(f"  [MultiAgentReAct] ✅ finish 调用，任务完成")
                break

            elif action == "plan":
                self._emit("planning", "📋 正在规划任务...")
                observation = {
                    "status": "success",
                    "message": "任务已规划。根据用户需求，建议依次调用: search_web（如需）→ generate_code → review_code → execute_code → analyze → finish",
                }

            elif action == "search_web":
                self._emit("researching", "🔍 正在全网搜索相关数据...")
                try:
                    searcher = get_web_file_searcher()
                    results = searcher.search_files(query, max_results=3)
                    downloaded = []
                    for r in results[:1]:
                        fname = searcher.download_file(r['url'], self.upload_dir)
                        if fname:
                            downloaded.append({"filename": fname, "title": r.get("title", "")})
                            selected_files.append(fname)
                    self.downloaded_files = downloaded
                    observation = {
                        "status": "success",
                        "downloaded": len(downloaded),
                        "files": downloaded,
                    }
                except Exception as e:
                    observation = {"status": "error", "error": str(e)}

            elif action == "generate_code":
                code_generations += 1
                if code_generations > MAX_CODE_GENERATIONS:
                    observation = {"status": "error", "error": f"代码生成次数已达上限 {MAX_CODE_GENERATIONS}"}
                else:
                    self._emit("coding", "💻 正在生成分析代码...")
                    code = _extract_python_code(raw_text)
                    if code:
                        self.current_code = code
                        observation = {
                            "status": "success",
                            "code_length": len(code),
                            "message": "代码已生成，请在下一轮调用 review_code 或 execute_code",
                        }
                    else:
                        observation = {"status": "error", "error": "未找到代码块"}

            elif action == "review_code":
                if not self.current_code:
                    observation = {"status": "error", "error": "还没有代码"}
                else:
                    self._emit("reviewing", "✅ 正在审查代码...")
                    # 简单静态检查
                    issues = []
                    if 'os.system' in self.current_code or 'subprocess' in self.current_code:
                        issues.append("危险调用")
                    # 试运行
                    trial = sandbox_execute(self.current_code, user_id=self.user_id)
                    if trial.get("success"):
                        self.last_exec_result = trial
                        self._update_files()
                        observation = {
                            "status": "success",
                            "issues": issues,
                            "trial_success": True,
                            "stdout_preview": trial.get("stdout", "")[:300],
                        }
                    else:
                        observation = {
                            "status": "error",
                            "issues": issues,
                            "trial_success": False,
                            "error": trial.get("stderr", "")[:300],
                        }

            elif action == "execute_code":
                if not self.current_code:
                    observation = {"status": "error", "error": "还没有代码"}
                else:
                    self._emit("executing", "⚡ 正在执行分析代码...")
                    self.last_exec_result = sandbox_execute(self.current_code, user_id=self.user_id)
                    self._update_files()
                    observation = self._summarize_observation()
                    if observation["status"] == "success":
                        self._emit("executing", "✅ 代码执行成功")
                    else:
                        self._emit("executing", f"⚠️ 执行失败: {observation.get('error', '')[:80]}")

            elif action == "analyze":
                if not self.last_exec_result.get("success"):
                    observation = {"status": "error", "error": "请先成功执行代码"}
                else:
                    self._emit("analyzing", "📊 正在提取洞察...")
                    stdout = self.last_exec_result.get("stdout", "")[:2000]
                    report = await self._generate_report(query, stdout)
                    self.final_report = report
                    observation = {
                        "status": "success",
                        "report_length": len(report),
                        "message": "洞察已提取",
                    }

            else:
                observation = {
                    "status": "error",
                    "error": f"未知工具: {action}。可用: plan, search_web, generate_code, review_code, execute_code, analyze, finish"
                }

            self.react_trace.append({
                "iteration": iteration,
                "thought": thought,
                "action": action,
                "action_input": action_input_str,
                "observation": observation,
            })

            # Observation 注入下一轮
            obs_text = f"Observation: {json.dumps(observation, ensure_ascii=False, default=str)}"
            messages.append(HumanMessage(content=f"{raw_text}\n\n{obs_text}"))
            logger.info(f"  [MultiAgentReAct] Observation: {str(observation)[:200]}...")

        else:
            logger.warning(f"  [MultiAgentReAct] ⚠️ 达到最大循环次数 {MAX_REACT_ITERATIONS}")
            if not self.final_report and self.last_exec_result.get("success"):
                stdout = self.last_exec_result.get("stdout", "")[:2000]
                self.final_report = await self._generate_report(query, stdout)

        exec_success = self.last_exec_result.get("success", False) if self.last_exec_result else False
        plots = self.last_exec_result.get("plots", []) if self.last_exec_result else []
        return {
            "success": exec_success or bool(self.final_report),
            "final_report": self.final_report or self.last_exec_result.get("stdout", "")[:2000],
            "generated_files": self.generated_files,
            "plots": plots,
            "downloaded_files": self.downloaded_files,
            "final_code": self.current_code,
            "stdout": self.last_exec_result.get("stdout", "") if self.last_exec_result else "",
            "stderr": self.last_exec_result.get("stderr", "") if self.last_exec_result else "",
            "react_trace": self.react_trace,
            "execution_time": round(time.time() - start_time, 2),
        }

    def _build_system_prompt(
        self, query: str, selected_files: List[str],
        file_block: str, mode: str, output_type: str
    ) -> str:
        mode_instruction = """
- 当前模式：智能数据分析（analysis）
  * 只读分析，不要修改上传的原始文件。
""" if mode == "analysis" else """
- 当前模式：智能数据编辑（transform）
  * 目标是清洗、合并、过滤、派生字段或重塑用户数据。
"""

        output_instruction = {
            "auto": "根据任务自动选择报告、图表、表格或文件输出。",
            "report": "优先生成结构化 Markdown 报告。",
            "chart": "必须至少保存 1 张关键 PNG 图表。",
            "table": "必须保存 1 个结果 CSV。",
            "file": "必须生成可下载文件。",
        }.get(output_type, "auto")

        return f"""你是一位资深数据科学团队的项目经理，协调多个专家完成复杂数据分析任务。

## 任务配置
{mode_instruction}
- 输出目标：{output_type} — {output_instruction}

## 可用专家工具（每次只能选择一个）

1. **plan** — 任务规划
   Action Input: {{"strategy": "分解任务步骤"}}
   使用时机：任务刚开始，需要先制定整体计划

2. **search_web** — 搜索并下载外部数据
   Action Input: {{}}
   使用时机：用户没有上传文件，或需要补充外部数据时

3. **generate_code** — 生成 Python 分析代码
   Action Input: {{"requirements": "具体需求描述"}}
   使用时机：需要写代码来分析数据
   代码必须放在 <python_code_block> 标签内

4. **review_code** — 审查并试运行代码
   Action Input: {{}}
   使用时机：generate_code 之后，检查代码是否有问题

5. **execute_code** — 执行当前代码
   Action Input: {{}}
   使用时机：代码已通过审查，需要正式执行获取结果

6. **analyze** — 提取深度洞察并生成报告
   Action Input: {{"focus": "分析重点"}}
   使用时机：代码执行成功，需要输出最终报告时

7. **finish** — 任务完成
   Action Input: {{"summary": "总结"}}
   使用时机：所有分析完成

## 数据文件上下文
{file_block}

## 强制规则
1. 代码必须完整可执行，所有产物保存到 GENERATED_DIR
2. 禁止硬编码绝对路径，使用 load_data() 读取文件
3. stdout 只输出关键摘要，不要 print 大表
4. 图表最多 3 张，figsize 不超过 (10,6)
5. 服务器资源有限：禁止并行、禁止网络请求

## 输出格式要求

每轮必须按以下格式输出：

Thought: 你的思考过程...
Action: 工具名称
Action Input: 工具参数 JSON

**重要规则：**
- 不要编造 Observation
- 如果代码执行失败，分析原因后重新 generate_code
- 最大循环 {MAX_REACT_ITERATIONS} 轮
- 如果 execute_code 成功，调用 analyze 生成报告，然后 finish
"""

    def _update_files(self):
        if self.last_exec_result:
            files = self.last_exec_result.get("generated_files", [])
            self.generated_files = list(dict.fromkeys(self.generated_files + files))

    def _summarize_observation(self) -> Dict[str, Any]:
        if not self.last_exec_result:
            return {"status": "error", "error": "没有执行结果"}
        success = self.last_exec_result.get("success", False)
        stdout = self.last_exec_result.get("stdout", "")
        stderr = self.last_exec_result.get("stderr", "")
        plots = self.last_exec_result.get("plots", [])
        files = self.last_exec_result.get("generated_files", [])
        return {
            "status": "success" if success else "error",
            "stdout_preview": stdout[:500] if stdout else "",
            "stderr_preview": stderr[:300] if stderr else "",
            "plots_generated": len(plots),
            "file_names": [os.path.basename(f) for f in files],
            "error": stderr[:300] if not success and stderr else None,
        }

    async def _generate_report(self, query: str, stdout: str) -> str:
        prompt = f"""基于以下分析结果生成 Markdown 报告。

用户请求：{query}
执行输出：{stdout[:2000]}
生成文件：{self.generated_files}

要求：专业精炼、Emoji增强、数据支撑、可执行建议。"""
        try:
            resp = self.llm.invoke([
                {"role": "system", "content": "你是专业的商业智能报告撰写专家。"},
                {"role": "user", "content": prompt},
            ])
            return resp.content if hasattr(resp, 'content') else str(resp)
        except Exception as e:
            logger.warning(f"  [MultiAgentReAct] 报告生成失败: {e}")
            return f"## 分析结果\n\n{stdout[:1500]}"
