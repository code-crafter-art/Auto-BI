import json
import logging
from langchain_core.messages import SystemMessage, HumanMessage
from sqlalchemy import text

from agents.state import AgentState
from agents.llm_setup import get_llm
from services.rag_service import rag_service
from services.web_search import web_search
from services.data_profiler import data_profiler
from database import engine

logger = logging.getLogger(__name__)


# ─────────────────────────────────────────────
# 1. Router Node — 意图识别 + 动态路由
# ─────────────────────────────────────────────
def router_node(state: AgentState) -> dict:
    """
    判断用户意图，输出精细化的 query_type 支持动态路由：
    - data_analysis: 正常走完整分析链路
    - re_chart:      仅重新生成图表（基于上轮数据）
    - follow_up:     延续上轮对话的上下文（跳过 RAG）
    - chit_chat:     闲聊，不触发分析
    - schema_query:  询问数据库结构
    """
    has_history = bool(state.get("history"))

    sys_msg = SystemMessage(f"""你是一个智能数据分析系统的意图分类专家。
根据用户输入，从以下类别中选择一个并仅输出该单词：

- data_analysis: 用户提出了一个**新的**数据分析需求，涉及查询数据库、统计数据、分析趋势等
- re_chart: 用户要求修改已有图表的展示方式，如"改成饼图"、"换种图表"、"换个样式"
- follow_up: 用户指的是之前问过的内容，如"刚才那个"、"上表"、"按州排序"、"把上张图"等延续性表达
- chit_chat: 纯闲聊、打招呼、问候，不涉及任何数据分析
- schema_query: 询问数据库有什么表、有什么字段、数据结构等
- web_research: 用户询问实时信息、新闻、外部数据、行业动态、最新趋势等需要联网获取的内容

注意：如果用户提到了"数据库"、"表"、"字段"、"结构"等词但意图是查询数据，应归类为 data_analysis 而非 schema_query。""")

    human_msg = HumanMessage(state["query"])
    resp = get_llm().invoke([sys_msg, human_msg])
    intent = resp.content.strip().lower()

    # 兜底: 未能识别的都按 data_analysis
    valid_intents = {"data_analysis", "chit_chat", "re_chart", "follow_up", "schema_query", "web_research"}
    if intent not in valid_intents:
        intent = "data_analysis"

    # follow_up 但无历史 → 降级为 data_analysis
    if intent == "follow_up" and not has_history:
        intent = "data_analysis"

    logger.info(f"  [Router] intent={intent}, query=\"{state['query'][:50]}...\"")

    return {
        "intent": intent,
        "retry_count": 0,
        "sql_error": None,
        "validation_feedback": None,
    }


# ─────────────────────────────────────────────
# 2. RAG Node — 业务指标检索
# ─────────────────────────────────────────────
def rag_node(state: AgentState) -> dict:
    """使用 ChromaDB 检索业务指标，返回扩展后的上下文"""
    try:
        results = rag_service.query_with_expansion(state["query"], n_results=3)
    except Exception as e:
        logger.warning(f"  [RAG] 检索失败 (可能未配置 Embedding API): {e}")
        return {"rag_context": ""}

    rag_context = rag_service.format_results(results, title="【业务指标与分析方法知识库 — 命中以下相关内容】")
    return {"rag_context": rag_context}


# ─────────────────────────────────────────────
# 3. Web Search Node — 联网资料搜集
# ─────────────────────────────────────────────
def web_search_node(state: AgentState) -> dict:
    """通过 DuckDuckGo 搜索互联网，为下游节点提供实时信息"""
    query = state["query"]
    logger.info(f"  [WebSearch] 正在搜索: \"{query[:60]}...\"")

    context = web_search(query, max_results=5)

    if context:
        logger.info(f"  [WebSearch] ✅ 获取到搜索结果 ({len(context)} 字符)")
        return {"web_context": context}

    # 搜索无结果 → 降级为普通数据分析，避免 Text2SQL 生成无效 SQL
    logger.info(f"  [WebSearch] ⚠️ 未获取到搜索结果，降级为 data_analysis")
    return {"web_context": "", "intent": "data_analysis"}


# ─────────────────────────────────────────────
# 4. Text2SQL Node — SQL 生成
# ─────────────────────────────────────────────
def _format_history(history: list) -> str:
    """格式化历史对话记录"""
    if not history:
        return ""
    lines = []
    for h in history[-3:]:  # 最多取最近 3 轮
        role = "用户" if h.get("role") == "user" else "AI"
        lines.append(f"[{role}]: {h.get('query', h.get('text', ''))}")
        if h.get("sql_query"):
            lines.append(f"  → SQL: {h['sql_query']}")
        if h.get("insights"):
            lines.append(f"  → 分析: {h['insights'][:100]}")
    return "\n".join(lines)


def text2sql_node(state: AgentState) -> dict:
    """将自然语言转为 SQL（注入数据画像 + 多轮对话上下文）"""
    profile_text = data_profiler.get_profile_text()
    history_text = _format_history(state.get("history", []))

    # 重试上下文
    error_prompt = ""
    if state.get("sql_error"):
        error_prompt = (
            f"\n\n⚠️ 上轮 SQL 执行出错:\n{state['sql_query']}\n"
            f"错误信息: {state['sql_error']}\n"
            f"请分析错误原因并修正 SQL。\n"
        )
    if state.get("validation_feedback"):
        error_prompt = (
            f"\n\n⚠️ 上轮 SQL 未通过语义验证:\n{state['sql_query']}\n"
            f"验证反馈: {state['validation_feedback']}\n"
            f"请修正 SQL。\n"
        )

    history_block = f"\n【历史对话上下文】:\n{history_text}\n" if history_text else ""

    sys_msg = SystemMessage(f"""你是一名高级电商数据架构师。请将自然语言转为准确的 SQL 查询。

{profile_text}

{history_block}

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

{state.get('rag_context', '')}

{state.get('web_context', '')}

{error_prompt}

**SQL 生成规则：**
1. 只输出纯粹的 SQL 代码，不要 Markdown 包裹（不要```sql）
2. 使用标准的 SQL 语法（兼容 SQLite 和 MySQL）
3. 日期函数推荐使用 strftime() 格式（兼容性好）
4. 反引号只用于**单独**的表名或列名，例如 `customer_city` 或 `olist_orders`
5. **绝对不要**对 `表名.列名` 整体加反引号（如 `` `c.customer_city` `` 是错误的），应写为 `c.customer_city` 或 c.`customer_city`
6. 如果用户需求模糊，根据上下文做合理假设并加注释说明""")

    human_msg = HumanMessage(state["query"])
    resp = get_llm().invoke([sys_msg, human_msg])

    sql_text = resp.content.replace("```sql", "").replace("```SQL", "").replace("```", "").strip()

    # 修复错误的反引号用法: `table.column` → table.`column`
    import re
    sql_text = re.sub(r'`(\w+)\.(\w+)`', r'\1.`\2`', sql_text)

    result = {"sql_query": sql_text}

    # 跟踪重试次数（防止 validator 或 executor 无限循环）
    if state.get("validation_feedback") or state.get("sql_error"):
        result["retry_count"] = state.get("retry_count", 0) + 1

    logger.info(f"  [Text2SQL] 生成 SQL:\n{sql_text[:200]}...")

    return result


# ─────────────────────────────────────────────
# 4. Validator Node — SQL 语义校验
# ─────────────────────────────────────────────
def validator_node(state: AgentState) -> dict:
    """检查生成的 SQL 是否匹配用户意图，防止答非所问"""
    sql = state.get("sql_query", "")
    if not sql:
        return {"validation_feedback": "SQL 为空"}

    sys_msg = SystemMessage(f"""你是一个 SQL 评审专家。请检查以下 SQL 是否准确地回答了用户的业务问题。

用户问题: {state['query']}
生成的 SQL:
{sql}

请分析：
1. SQL 是否在回答用户的问题？（而非跑题）
2. 聚合逻辑是否正确？（如"平均"用了 AVG 而非 COUNT、"占比"用了除法）
3. 连接条件是否合理？
4. WHERE 条件是否可能过度过滤？

输出 JSON 格式（不要其他内容）:
{{"valid": true/false, "feedback": "如果无效，说明问题和修正方向；如果有效，写 '通过'"}}
""")

    human_msg = HumanMessage("请根据系统指令检查上述 SQL 并输出 JSON 评审结果。")
    resp = get_llm().invoke([sys_msg, human_msg])
    try:
        content = resp.content.replace("```json", "").replace("```", "").strip()
        result = json.loads(content)
        if not result.get("valid", True):
            logger.warning(f"  [Validator] ❌ SQL 未通过: {result.get('feedback', '')}")
            return {"validation_feedback": result.get("feedback", "SQL 语义不匹配")}
        logger.info(f"  [Validator] ✅ SQL 验证通过")
        return {"validation_feedback": None}
    except (json.JSONDecodeError, Exception) as e:
        logger.warning(f"  [Validator] 解析失败，放行: {e}")
        return {"validation_feedback": None}


# ─────────────────────────────────────────────
# 5. Executor Node — 数据库执行
# ─────────────────────────────────────────────
def executor_node(state: AgentState) -> dict:
    """执行 SQL，出错时返回错误信息供自愈"""
    sql = state["sql_query"]
    logger.info(f"  [Executor] 执行 SQL:\n{sql}")

    try:
        with engine.connect() as conn:
            result = conn.execute(text(sql))
            rows = [dict(row._mapping) for row in result]
            logger.info(f"  [Executor] ✅ 成功，返回 {len(rows)} 行")
            return {"sql_result": rows, "sql_error": None}
    except Exception as e:
        logger.warning(f"  [Executor] ❌ 执行失败: {e}")
        return {"sql_error": str(e), "retry_count": state["retry_count"] + 1}


# ─────────────────────────────────────────────
# 6. Analyst Node — 图表 + 洞察生成
# ─────────────────────────────────────────────
def analyst_node(state: AgentState) -> dict:
    """生成 ECharts 图表配置 + 业务洞察 / 网络搜索摘要"""
    allowed_types = {"bar", "line", "pie", "scatter", "area", "radar", "funnel", "treemap", "heatmap", "candlestick", "boxplot"}
    sql_result = state.get("sql_result", [])
    web_context = state.get("web_context", "")

    # 情况1: 纯网络搜索结果（没有SQL数据）
    if web_context and not sql_result:
        logger.info(f"  [Analyst] 基于网络搜索结果生成摘要")
        try:
            sys_msg = SystemMessage(f"""你是专业的信息分析专家。请基于以下网络搜索结果，为用户生成一份简洁、条理清晰的摘要报告。

搜索结果:
{web_context}

用户原始问题: {state.get('query', '')}

要求:
1. 先给出核心结论（1-2句话）
2. 然后分点列出关键信息（3-5条）
3. 最后给出参考价值说明
4. 输出格式为纯文本，不需要 JSON 包裹""")

            resp = get_llm().invoke([sys_msg])
            return {"charts": [], "insights": resp.content.strip()}
        except Exception as e:
            logger.warning(f"  [Analyst] 搜索摘要生成失败: {e}")
            return {"charts": [], "insights": web_context}

    # 情况2: 常规 SQL 数据分析（原有逻辑）
    if not sql_result:
        return {"charts": [], "insights": "查询结果为空，无法生成可视化图表。"}

    pref = state.get("chart_preferences", "auto")
    pref_instruction = ""
    if pref and pref != "auto":
        type_names = {"bar": "柱状图", "line": "折线图", "pie": "饼图", "radar": "雷达图"}
        pref_instruction = f"\n用户图表偏好：优先使用 {type_names.get(pref, pref)}。"

    history_text = _format_history(state.get("history", []))

    sys_msg = SystemMessage(f"""你是数据可视化专家。根据数据选择**唯一最合适的图表类型**，输出 1 个 ECharts 配置。

{pref_instruction}
{"【历史对话上下文】:\n" + history_text if history_text else ""}

**图表模板库 — 根据场景选择最合适的 1 种：**

1. **bar**（柱状图）— 分类对比，如各州订单量、各品类销售额
2. **line**（折线图）— 时间趋势，如月度销售走势、YoY 增长
3. **area**（面积图）— 强调体积变化的时间趋势，如累计用户增长
4. **pie**（饼图）— 占比构成（分类 ≤ 7 项时用），如各品类份额
5. **radar**（雷达图）— 多维度综合对比，如各区域在多指标上的表现
6. **scatter**（散点图）— 两变量相关性，如客单价 vs 购买频次
7. **funnel**（漏斗图）— 转化漏斗，如浏览→加购→付款各环节人数
8. **treemap**（矩形树图）— 层次化占比，如大洲→国家→城市的数据层级
9. **heatmap**（热力图）— 二维交叉密度，如星期×小时的订单热度
10. **bar+line 双轴图** — 两个不同量纲指标对比，如柱状图展示销售额 + 折线展示增长率

输出 JSON（不要 Markdown 包裹）:
{{
  "charts": [
    {{
      "type": "选择的类型",
      "title": "简体中文标题",
      "xAxis": {{"type": "category", "data": [...]}},
      "yAxis": {{"type": "value", "name": "单位"}},
      "series": [{{"name": "系列名", "data": [...], "type": "图表类型"}}],
      "tooltip": {{}},
      "legend": {{}}
    }}
  ],
  "insights": "输出格式化的业务分析报告，严禁展示 Python 代码或『## Python 代码』字样。结构应包含：
## 数据分析结果与业务洞察
### 1. 数据概览 (核心指标、数据质量)
### 2. 核心维度分析 (根据数据内容选择 2-3 个核心业务维度进行深入拆解)
### 3. 趋势与规律分析 (发现数据中的规律或异常)
### 4. 业务洞察 (提供业务行动建议与下一步探索方向)"
}}

**关键规则：**
- 只输出 **1 个**最合适的图表，不要多图
- pie/radar/funnel/treemap 不需要 xAxis/yAxis
- 双轴图：series 中放两个系列，第二个系列加 {{"yAxisIndex": 1}}
- 数值必须为数字类型，不要加引号
- 标题和标签使用简体中文""")

    limit_result = str(sql_result[:50])
    human_msg = HumanMessage(f"查询结果数据:\n{limit_result}")

    resp = get_llm().invoke([sys_msg, human_msg])

    try:
        content = resp.content

        # 增强的JSON解析：处理各种边缘情况
        content = content.strip()

        # 找到第一个 { 和匹配的最后一个 }，处理LLM可能输出的额外内容
        start = content.find('{')
        if start >= 0:
            brace_count = 0
            end = -1
            for i, char in enumerate(content[start:]):
                if char == '{':
                    brace_count += 1
                elif char == '}':
                    brace_count -= 1
                    if brace_count == 0:
                        end = start + i
                        break
            if end >= 0:
                content = content[start:end+1]

        # 解析
        data = json.loads(content)

        charts = data.get("charts", [])
        insights = data.get("insights", "未生成有效洞察。")

        valid_charts = []
        for chart in charts:
            if not isinstance(chart, dict):
                continue
            ct = chart.get("type")
            if ct not in allowed_types:
                ct = "bar"
            series = chart.get("series", [])
            if ct == "area":
                for item in series:
                    if isinstance(item, dict):
                        item.setdefault("areaStyle", {})
            if ct != "pie" and series:
                for item in series:
                    if isinstance(item, dict):
                        item["type"] = item.get("type") or ct
            valid_charts.append(chart)

        return {"charts": valid_charts[:2], "insights": insights}

    except json.JSONDecodeError as e:
        logger.warning(f"  [Analyst] JSON 解析失败: {e}")
        return {"charts": [], "insights": f"图表生成失败，请重试。"}
    except Exception as e:
        logger.warning(f"  [Analyst] 错误: {e}")
        return {"charts": [], "insights": f"生成分析时出错: {e}"}
