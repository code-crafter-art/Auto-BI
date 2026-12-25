"""
ReAct Agent Node — 替代固定 Text2SQL→Validator→Executor 流水线

核心设计：
  Thought → Action → Observation → Thought → ... (循环)

可用 Action（工具）：
  - execute_sql: 执行 SQL，返回数据或错误
  - finish:      SQL 执行成功，结束循环，输出结果

LLM 通过 Observation 看到执行结果，自主决定下一步动作。
"""
import json
import logging
import re
from typing import Dict, List, Any, Optional

from langchain_core.messages import SystemMessage, HumanMessage
from sqlalchemy import text

from agents.state import AgentState
from agents.llm_setup import get_llm
from services.data_profiler import data_profiler
from services.rag_service import rag_service
from database import engine

logger = logging.getLogger(__name__)

# ─────────────────────────────────────────────
# 配置
# ─────────────────────────────────────────────
MAX_REACT_ITERATIONS = 6          # 最大循环轮数
MAX_SQL_EXECUTIONS = 4            # 最多尝试执行 SQL 几次（防止无限 execute_sql）


# ─────────────────────────────────────────────
# 工具函数（供 ReAct Agent 调用）
# ─────────────────────────────────────────────

def _execute_sql(sql: str) -> Dict[str, Any]:
    """执行 SQL，返回标准 Observation 格式"""
    if not sql or not sql.strip():
        return {"status": "error", "error": "SQL 为空", "rows": []}

    logger.info(f"  [ReAct→execute_sql] 执行:\n{sql[:200]}...")
    try:
        with engine.connect() as conn:
            result = conn.execute(text(sql))
            rows = [dict(row._mapping) for row in result]
            logger.info(f"  [ReAct→execute_sql] ✅ 成功，返回 {len(rows)} 行")
            return {
                "status": "success",
                "row_count": len(rows),
                "rows": rows[:20],           # 截断，避免 Observation 太长
                "columns": list(rows[0].keys()) if rows else [],
                "error": None,
            }
    except Exception as e:
        logger.warning(f"  [ReAct→execute_sql] ❌ 失败: {e}")
        return {
            "status": "error",
            "error": str(e),
            "rows": [],
            "row_count": 0,
            "columns": [],
        }


def _format_history(history: list) -> str:
    """格式化历史对话记录"""
    if not history:
        return ""
    lines = []
    for h in history[-3:]:
        role = "用户" if h.get("role") == "user" else "AI"
        lines.append(f"[{role}]: {h.get('query', h.get('text', ''))}")
        if h.get("sql_query"):
            lines.append(f"  → SQL: {h['sql_query']}")
    return "\n".join(lines)


# ─────────────────────────────────────────────
# ReAct 提示词构建
# ─────────────────────────────────────────────

def _build_react_system_prompt(state: AgentState) -> str:
    """构建 ReAct 系统提示词"""
    profile_text = data_profiler.get_profile_text()
    history_text = _format_history(state.get("history", []))
    rag_context = state.get("rag_context", "")
    web_context = state.get("web_context", "")

    history_block = f"\n【历史对话上下文】:\n{history_text}\n" if history_text else ""
    rag_block = f"\n【业务指标知识库】:\n{rag_context}\n" if rag_context else ""
    web_block = f"\n【网络搜索资料】:\n{web_context}\n" if web_context else ""

    return f"""你是一位高级电商数据架构师。你的任务是将用户的自然语言分析需求转化为正确的 SQL 查询并执行。

你必须通过 **思考 → 行动 → 观察** 的循环来逐步完成任务。

{profile_text}

**Olist 四张核心表及其关系：**

1. **olist_customers** (客户维度表)
   - customer_id: PK
   - customer_unique_id: 客户真实 ID（跨订单去重）
   - customer_state: 州缩写 ('SP','RJ','MG','RS','PR' 等)
   - customer_city: 城市名（葡萄牙语）

2. **olist_orders** (订单表)
   - order_id: PK
   - customer_id: FK → olist_customers
   - order_status: 'delivered','processing','shipped','cancelled' 等
   - order_purchase_timestamp: 下单时间
   - order_estimated_delivery_date: 预计送达
   - order_delivered_customer_date: 实际送达（可能 NULL）

3. **olist_order_items** (订单明细表)
   - id: PK
   - order_id: FK → olist_orders
   - product_id: FK → olist_products
   - price: 商品价格
   - freight_value: 运费

4. **olist_products** (商品表)
   - product_id: PK
   - product_category_name: 商品分类

**表连接关系：**
- olist_orders → olist_customers: ON o.customer_id = c.customer_id
- olist_orders → olist_order_items: ON o.order_id = oi.order_id
- olist_order_items → olist_products: ON oi.product_id = p.product_id

{history_block}
{rag_block}
{web_block}

─────────────────────────────────────────────
可用工具（每次只能选择一个）：

1. **execute_sql** — 执行 SQL 查询
   Action Input: {{"sql": "SELECT ..."}}
   返回：执行结果数据，或错误信息

2. **finish** — SQL 执行成功，任务完成
   Action Input: {{"sql": "最终 SQL", "summary": "简要说明为什么这个 SQL 回答了用户问题"}}
   注意：只有当你确认 SQL 执行成功且结果合理时，才能调用 finish。

─────────────────────────────────────────────
SQL 生成规则：
1. 使用标准 SQL 语法（兼容 SQLite 和 MySQL）
2. 日期函数推荐 strftime() 格式
3. 反引号只用于单独的表名或列名，如 `customer_city`
4. **绝对不要**对 `表名.列名` 整体加反引号（如 `` `c.customer_city` `` 是错误的）
5. 如果用户需求模糊，做合理假设并加注释

─────────────────────────────────────────────
输出格式要求（严格遵循）：

每轮必须按以下格式输出：

Thought: 你的思考过程...（分析需求、选择表、设计查询、看到错误后如何修正等）
Action: 工具名称（execute_sql 或 finish）
Action Input: 工具参数 JSON

**重要规则：**
- 不要编造 Observation，Observation 由系统自动填充
- 如果 SQL 执行报错，请在 Thought 中分析原因，然后重新生成 SQL 再次执行
- 如果连续多次执行失败，尝试简化 SQL 或换表查询
- 最大循环 {MAX_REACT_ITERATIONS} 轮，请高效利用每一轮
- SQL 代码不要加 Markdown 包裹（不要 ```sql）
"""


# ─────────────────────────────────────────────
# ReAct 解析器
# ─────────────────────────────────────────────

def _parse_react_output(text: str) -> Optional[Dict[str, str]]:
    """
    从 LLM 输出中提取 Thought, Action, Action Input

    支持格式：
      Thought: ...
      Action: execute_sql
      Action Input: {"sql": "SELECT ..."}
    """
    thought = ""
    action = ""
    action_input = ""

    # 提取 Thought
    thought_match = re.search(r'Thought:\s*(.*?)(?=\nAction:|$)', text, re.DOTALL | re.IGNORECASE)
    if thought_match:
        thought = thought_match.group(1).strip()

    # 提取 Action
    action_match = re.search(r'Action:\s*(\w+)', text, re.IGNORECASE)
    if action_match:
        action = action_match.group(1).strip().lower()

    # 提取 Action Input (JSON)
    # 支持 ```json 包裹或裸 JSON
    ai_match = re.search(
        r'Action Input:\s*(?:```(?:json)?\s*)?(.*?)\s*(?:```|$)',
        text,
        re.DOTALL | re.IGNORECASE
    )
    if ai_match:
        action_input = ai_match.group(1).strip()
        # 尝试提取完整的 JSON（处理 LLM 输出后有多余内容的情况）
        try:
            # 找到第一个 { 和匹配的 }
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
        except Exception:
            pass

    if not action:
        return None

    return {
        "thought": thought,
        "action": action,
        "action_input": action_input,
    }


# ─────────────────────────────────────────────
# ReAct Agent 主循环
# ─────────────────────────────────────────────

def react_node(state: AgentState) -> dict:
    """
    ReAct Agent 节点 — 替代 Text2SQL + Validator + Executor

    执行循环：
      1. LLM 生成 Thought + Action
      2. 解析 Action，调用工具
      3. 工具返回 Observation
      4. Observation 注入对话历史
      5. 重复直到 finish 或达到最大轮数
    """
    query = state["query"]
    system_prompt = _build_react_system_prompt(state)

    # 对话历史（用于 ReAct 循环）
    messages = [
        SystemMessage(content=system_prompt),
        HumanMessage(content=f"用户需求: {query}\n\n请开始思考并完成任务。")
    ]

    # 执行轨迹
    react_trace: List[Dict[str, Any]] = []
    sql_executions = 0
    final_sql = ""
    final_result: List[Dict[str, Any]] = []
    sql_error: Optional[str] = None

    for iteration in range(1, MAX_REACT_ITERATIONS + 1):
        logger.info(f"  [ReAct] ========== 第 {iteration}/{MAX_REACT_ITERATIONS} 轮 ==========")

        # ── 1. LLM 生成 Thought + Action ──
        llm = get_llm()
        resp = llm.invoke(messages)
        raw_text = resp.content if hasattr(resp, 'content') else str(resp)

        # ── 2. 解析输出 ──
        parsed = _parse_react_output(raw_text)
        if not parsed:
            logger.warning(f"  [ReAct] 无法解析输出，尝试直接提取 SQL...")
            # 兜底：尝试从文本中提取 SQL
            sql_match = re.search(r'```sql\n(.*?)```', raw_text, re.DOTALL)
            if sql_match:
                final_sql = sql_match.group(1).strip()
                exec_result = _execute_sql(final_sql)
                if exec_result["status"] == "success":
                    final_result = exec_result["rows"]
                    break
            # 仍然失败，结束循环
            react_trace.append({
                "iteration": iteration,
                "raw": raw_text[:500],
                "error": "无法解析 ReAct 输出",
            })
            break

        thought = parsed["thought"]
        action = parsed["action"]
        action_input_str = parsed["action_input"]

        logger.info(f"  [ReAct] Thought: {thought[:150]}...")
        logger.info(f"  [ReAct] Action: {action}")

        # ── 3. 执行 Action ──
        observation: Dict[str, Any] = {}

        if action == "finish":
            # ── 任务完成 ──
            try:
                finish_data = json.loads(action_input_str) if action_input_str else {}
            except json.JSONDecodeError:
                finish_data = {}

            final_sql = finish_data.get("sql", "")
            # 如果 finish 时还没有执行过 SQL，尝试执行一次
            if not final_result and final_sql:
                exec_result = _execute_sql(final_sql)
                if exec_result["status"] == "success":
                    final_result = exec_result["rows"]
                else:
                    sql_error = exec_result["error"]

            react_trace.append({
                "iteration": iteration,
                "thought": thought,
                "action": action,
                "action_input": finish_data,
                "observation": {"status": "finished", "summary": finish_data.get("summary", "")},
            })
            logger.info(f"  [ReAct] ✅ finish 调用，任务完成")
            break

        elif action == "execute_sql":
            # ── 执行 SQL ──
            try:
                action_data = json.loads(action_input_str) if action_input_str else {}
            except json.JSONDecodeError:
                observation = {"status": "error", "error": f"Action Input JSON 解析失败: {action_input_str[:200]}"}
                action_data = {}

            sql = action_data.get("sql", "").strip()
            if not sql:
                observation = {"status": "error", "error": "SQL 为空，请提供有效的 SQL 查询"}
            else:
                final_sql = sql
                sql_executions += 1
                exec_result = _execute_sql(sql)
                observation = exec_result

                if exec_result["status"] == "success":
                    final_result = exec_result["rows"]
                    sql_error = None
                else:
                    sql_error = exec_result["error"]

            # 限制 SQL 执行次数
            if sql_executions >= MAX_SQL_EXECUTIONS:
                observation["warning"] = f"已执行 {sql_executions} 次 SQL，接近上限。请确保下一次调用 finish，或简化查询。"

        else:
            observation = {
                "status": "error",
                "error": f"未知工具: {action}。可用工具: execute_sql, finish"
            }

        # ── 4. 记录轨迹 ──
        react_trace.append({
            "iteration": iteration,
            "thought": thought,
            "action": action,
            "action_input": action_input_str,
            "observation": observation,
        })

        # ── 5. 构造 Observation 消息，注入下一轮 ──
        obs_text = f"Observation: {json.dumps(observation, ensure_ascii=False, default=str)}"
        messages.append(HumanMessage(content=f"{raw_text}\n\n{obs_text}"))

        logger.info(f"  [ReAct] Observation: {str(observation)[:200]}...")

        # 安全检查：如果已经执行成功但 LLM 没有 finish，强制结束
        if sql_executions >= MAX_SQL_EXECUTIONS and final_result:
            logger.info(f"  [ReAct] SQL 执行已达上限且有结果，强制结束")
            break

    else:
        # 达到最大轮数
        logger.warning(f"  [ReAct] ⚠️ 达到最大循环次数 {MAX_REACT_ITERATIONS}")
        if not final_result and final_sql:
            # 最后一次尝试执行当前 SQL
            exec_result = _execute_sql(final_sql)
            if exec_result["status"] == "success":
                final_result = exec_result["rows"]
                sql_error = None
            else:
                sql_error = exec_result["error"]

    # ── 返回状态 ──
    logger.info(f"  [ReAct] 循环结束，最终 SQL: {final_sql[:200]}...")
    logger.info(f"  [ReAct] 结果行数: {len(final_result)}, 错误: {sql_error}")

    return {
        "sql_query": final_sql,
        "sql_result": final_result if final_result else None,
        "sql_error": sql_error,
        "retry_count": sql_executions,
        "validation_feedback": None,       # ReAct 不再需要单独的 validator
        "react_trace": react_trace,        # 完整执行轨迹（可用于调试和前端展示）
    }
