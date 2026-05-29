from langchain_openai import ChatOpenAI
from config import settings
import logging

logger = logging.getLogger(__name__)

# 运行时 LLM 配置覆盖（通过 API 动态切换，不修改 .env）
_runtime_overrides = {}

# 缓存的 LLM 实例，配置变化时自动重建
_llm_instance = None
_llm_instance_config = None


class MockLLM:
    """本地 Mock LLM — 无 API Key 时使用，返回预设响应"""
    def __init__(self):
        pass

    def invoke(self, messages: list):
        prompt = " ".join(m.content for m in messages)

        class MockResponse:
            def __init__(self, c):
                self.content = c

        logger.info(f"👉 [MockLLM] 模拟返回结果")

        # Router: 意图分类
        if "意图分类专家" in prompt or "从以下类别中选择" in prompt:
            if "你好" in prompt or "嗨" in prompt or "hello" in prompt.lower():
                return MockResponse("chit_chat")
            return MockResponse("data_analysis")

        # Validator: SQL 校验
        if "SQL 评审专家" in prompt:
            return MockResponse('{"valid": true, "feedback": "通过"}')

        # Text2SQL: SQL 生成
        if "SQL 查询" in prompt or "SQL 代码" in prompt or "电商数据架构师" in prompt:
            return MockResponse(
                "SELECT c.customer_state, COUNT(o.order_id) as total_orders "
                "FROM olist_customers c "
                "JOIN olist_orders o ON c.customer_id = o.customer_id "
                "GROUP BY c.customer_state ORDER BY total_orders DESC LIMIT 5"
            )

        # Analyst: ECharts 生成
        if "ECharts" in prompt or "数据可视化工程师" in prompt:
            return MockResponse(
                '{"charts": [{"type": "bar", "title": "各州订单量排名", '
                '"xAxis": {"type": "category", "data": ["SP", "RJ", "MG", "RS", "PR"]}, '
                '"yAxis": {"type": "value", "name": "订单数"}, '
                '"series": [{"name": "订单量", "type": "bar", "data": [42000, 15000, 8000, 6000, 5000]}], '
                '"tooltip": {}, "legend": {}}], '
                '"insights": "圣保罗州(SP)以42000单遥遥领先，占总订单量的55%以上，是Olist平台的核心市场。"}'
            )

        return MockResponse('{"error": "mock_unhandled"}')


def get_effective_config():
    """获取生效的 LLM 配置（运行时覆盖优先）"""
    cfg = {
        "api_key": settings.LLM_API_KEY,
        "base_url": settings.LLM_BASE_URL,
        "model_name": settings.LLM_MODEL_NAME,
    }
    cfg.update(_runtime_overrides)
    return cfg


def configure_llm(api_key: str = None, base_url: str = None, model_name: str = None):
    """运行时切换 LLM 配置（由 API 调用触发）"""
    global _runtime_overrides, _llm_instance, _llm_instance_config
    _runtime_overrides = {}
    if api_key:
        _runtime_overrides["api_key"] = api_key
    if base_url:
        _runtime_overrides["base_url"] = base_url
    if model_name:
        _runtime_overrides["model_name"] = model_name
    _llm_instance = None
    _llm_instance_config = None
    logger.info(f"🔄 LLM 配置已切换: {get_effective_config()}")


def get_llm():
    global _llm_instance, _llm_instance_config
    current_cfg = get_effective_config()

    # 配置未变且已有实例 → 复用
    if _llm_instance is not None and _llm_instance_config == current_cfg:
        return _llm_instance

    # 重建实例
    _llm_instance_config = current_cfg
    if not current_cfg["api_key"] or current_cfg["api_key"] == "your_api_key_here":
        logger.warning("⚠️ 未配置 LLM_API_KEY，使用 MockLLM 模式运行")
        _llm_instance = MockLLM()
    else:
        _llm_instance = ChatOpenAI(
            api_key=current_cfg["api_key"],
            base_url=current_cfg["base_url"],
            model=current_cfg["model_name"],
            temperature=0.1,
        )
        logger.info(f"✅ LLM 已初始化: {current_cfg['model_name']}")
    return _llm_instance
