"""
LLM 配置与调用层 - 深度优化版
集成：缓存、重试、熔断、指标收集
"""
import json
import time
import logging
from typing import Any, Dict, List, Optional, Tuple

from langchain_openai import ChatOpenAI
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import BaseMessage, HumanMessage, SystemMessage

from config import settings

# 导入新基础设施
from .core.cache import get_llm_cache, cache_key
from .core.retry import (
    with_llm_retry,
    LLM_RETRY_POLICY,
    get_circuit_breaker,
    CircuitBreakerOpen,
)
from .core.metrics import metrics, record_llm_call

logger = logging.getLogger(__name__)

# 运行时 LLM 配置覆盖（通过 API 动态切换，不修改 .env）
_runtime_overrides: Dict[str, Any] = {}

# 缓存的 LLM 实例，配置变化时自动重建
_llm_instance: Optional[BaseChatModel] = None
_llm_instance_config: Optional[Dict[str, Any]] = None

# 全局 LLM 熔断器
llm_circuit_breaker = get_circuit_breaker(
    "llm_api",
    failure_threshold=0.3,
    min_requests=5,
    open_timeout=60.0,
)


class MockLLM:
    """本地 Mock LLM — 无 API Key 时使用，返回预设响应"""

    def __init__(self):
        self.temperature = 0.0
        self.model_name = "mock-llm"

    def invoke(self, messages: List[BaseMessage]) -> Any:
        """模拟 LLM 调用"""
        # 将消息内容拼接为一个字符串
        prompt_parts = []
        for msg in messages:
            if isinstance(msg, SystemMessage):
                prompt_parts.append(f"System: {msg.content}")
            elif isinstance(msg, HumanMessage):
                prompt_parts.append(f"Human: {msg.content}")
            else:
                prompt_parts.append(str(msg.content))

        prompt = "\n".join(prompt_parts).lower()
        logger.info(f"👉 [MockLLM] 模拟 LLM 调用，prompt 长度: {len(prompt)} 字符")

        # 创建模拟响应对象
        class MockResponse:
            def __init__(self, content: str):
                self.content = content
                self.response_metadata = {
                    "token_usage": {
                        "prompt_tokens": len(prompt) // 4,
                        "completion_tokens": len(content) // 4,
                        "total_tokens": len(prompt + content) // 4,
                    },
                    "model": "mock-llm",
                }

        # Router: 意图分类
        if "意图分类专家" in prompt or "从以下类别中选择" in prompt:
            if "你好" in prompt or "嗨" in prompt or "hello" in prompt:
                return MockResponse("chit_chat")
            return MockResponse("data_analysis")

        # Validator: SQL 校验
        if "SQL 评审专家" in prompt or "sql" in prompt and "valid" in prompt:
            return MockResponse('{"valid": true, "feedback": "SQL 语法正确，可以执行"}')

        # Text2SQL: SQL 生成
        if "SQL 查询" in prompt or "SQL 代码" in prompt or "电商数据架构师" in prompt:
            return MockResponse(
                "SELECT \n  strftime('%Y-%m', order_date) as month,\n  COUNT(*) as total_orders,\n  SUM(amount) as total_amount\nFROM orders\nGROUP BY month\nORDER BY month"
            )

        # Analyst: 分析洞察
        if "洞察" in prompt or "insight" in prompt or "分析师" in prompt:
            return MockResponse(json.dumps({
                "executive_summary": "数据显示业务整体健康，核心指标稳步增长",
                "key_findings": [
                    {"finding": "月均订单量增长15%", "evidence": "过去6个月数据", "impact": "high", "confidence": 0.95},
                    {"finding": "客单价提升8%", "evidence": "平均订单金额统计", "impact": "medium", "confidence": 0.88}
                ],
                "trends": [{"name": "订单增长", "direction": "上升", "magnitude": "+15%", "description": "持续增长趋势"}],
                "anomalies": [],
                "correlations": [],
                "recommendations": [{"action": "加强高价值客户运营", "priority": "高", "expected_impact": "提升客单价"}],
                "further_research": ["客户分群分析", "季节性影响研究"]
            }, ensure_ascii=False))

        # Coder: 代码生成
        if "代码" in prompt or "python" in prompt or "coder" in prompt:
            return MockResponse("""
```python
import pandas as pd
import matplotlib.pyplot as plt

# 加载数据
df = load_data('data.csv')

# 基本信息
print("数据形状:", df.shape)
print("列名:", df.columns.tolist())

# 缺失值检查
print("\\n缺失值统计:")
print(df.isnull().sum())

# 核心分析
print("\\n关键指标:")
print(df.describe())

# 可视化
plt.figure(figsize=(12, 6))
df.groupby('category')['value'].mean().plot(kind='bar')
plt.title('各分类平均值')
plt.tight_layout()
plt.savefig(os.path.join(GENERATED_DIR, 'category_analysis.png'), dpi=150)
plt.close()

print("\\n分析完成!")
```
            """)

        # Reporter: 报告生成
        if "报告" in prompt or "report" in prompt:
            return MockResponse("""
# 📊 数据分析报告

## 🎯 执行摘要
本次分析涵盖了数据的完整生命周期，从数据质量检查到深度洞察提取。

## 💡 核心发现
1. **业务增长稳定**：核心指标保持健康增长态势
2. **数据质量良好**：缺失率低于5%，数据可信度高

## 📈 趋势分析
数据呈现明显的增长趋势，季节性波动在正常范围内。

## 🚀 行动建议
建议进一步优化高价值客户的运营策略，提升客户生命周期价值。
            """)

        # 默认响应
        return MockResponse('{"error": "mock_unhandled", "message": "Mock LLM 收到未知类型请求"}')


def get_effective_config() -> Dict[str, Any]:
    """获取生效的 LLM 配置（运行时覆盖优先）"""
    cfg = {
        "api_key": settings.LLM_API_KEY,
        "base_url": settings.LLM_BASE_URL,
        "model_name": settings.LLM_MODEL_NAME,
        "temperature": getattr(settings, "LLM_TEMPERATURE", 0.1),
        "timeout": getattr(settings, "LLM_TIMEOUT", 60),
        "max_retries": getattr(settings, "LLM_MAX_RETRIES", 2),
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


def get_llm() -> BaseChatModel:
    """获取 LLM 实例（带缓存）"""
    global _llm_instance, _llm_instance_config
    current_cfg = get_effective_config()

    # 配置未变且已有实例 → 复用
    if _llm_instance is not None and _llm_instance_config == current_cfg:
        return _llm_instance

    # 重建实例
    _llm_instance_config = current_cfg.copy()

    if not current_cfg["api_key"] or current_cfg["api_key"] == "your_api_key_here":
        logger.warning("⚠️ 未配置 LLM_API_KEY，使用 MockLLM 模式运行")
        _llm_instance = MockLLM()
    else:
        _llm_instance = ChatOpenAI(
            api_key=current_cfg["api_key"],
            base_url=current_cfg["base_url"],
            model=current_cfg["model_name"],
            temperature=current_cfg["temperature"],
            timeout=current_cfg["timeout"],
            max_retries=current_cfg["max_retries"],
        )
        logger.info(f"✅ LLM 已初始化: {current_cfg['model_name']}")

    return _llm_instance


def _make_cache_key(messages: List[BaseMessage], **kwargs) -> str:
    """生成 LLM 调用的缓存键"""
    # 将消息内容序列化
    msg_contents = []
    for msg in messages:
        msg_type = type(msg).__name__
        msg_contents.append(f"{msg_type}:{msg.content}")

    # 加上关键参数
    param_parts = [f"{k}={v}" for k, v in sorted(kwargs.items())]

    full_key = "|".join(msg_contents + param_parts)
    return cache_key(full_key)


@with_llm_retry
def _invoke_llm_with_retry(
    llm: BaseChatModel,
    messages: List[BaseMessage],
    use_cache: bool = True,
    cache_ttl: float = 3600,
) -> Any:
    """
    带重试和缓存的 LLM 调用（内部函数）

    Args:
        llm: LLM 实例
        messages: 消息列表
        use_cache: 是否使用缓存
        cache_ttl: 缓存 TTL（秒）
    """
    start_time = time.time()

    # 检查缓存
    cache = get_llm_cache()
    cache_key_str = None

    if use_cache:
        cache_key_str = _make_cache_key(messages, model=getattr(llm, 'model_name', 'unknown'))
        cached_result = cache.get(cache_key_str)
        if cached_result is not None:
            logger.debug(f"⚡ LLM 缓存命中")
            metrics.inc("llm_cache_hits_total")
            return cached_result

    # 实际调用
    try:
        result = llm.invoke(messages)

        # 记录成功指标
        duration = time.time() - start_time
        token_count = 0
        if hasattr(result, 'response_metadata'):
            token_usage = result.response_metadata.get('token_usage', {})
            token_count = token_usage.get('total_tokens', 0)

        record_llm_call(
            model=getattr(llm, 'model_name', 'unknown'),
            duration=duration,
            token_count=token_count,
        )

        # 写入缓存
        if use_cache and cache_key_str:
            cache.put(cache_key_str, result, ttl=cache_ttl)

        return result

    except Exception as e:
        # 错误已经在重试装饰器中处理
        logger.error(f"❌ LLM 调用失败: {type(e).__name__}: {e}")
        raise


def llm_invoke(
    system_prompt: str,
    user_prompt: str,
    temperature: Optional[float] = None,
    use_cache: bool = True,
    cache_ttl: float = 3600,
    json_mode: bool = False,
) -> str:
    """
    便捷的 LLM 调用函数

    Args:
        system_prompt: 系统提示词
        user_prompt: 用户提示词
        temperature: 温度参数（覆盖默认值）
        use_cache: 是否使用缓存
        cache_ttl: 缓存 TTL（秒）
        json_mode: 是否启用 JSON 模式（会清理输出）

    Returns:
        LLM 响应内容字符串
    """
    llm = get_llm()

    # 构造消息
    messages = [
        SystemMessage(content=system_prompt),
        HumanMessage(content=user_prompt),
    ]

    # 如果指定了不同的 temperature，创建临时实例（不缓存）
    if temperature is not None and temperature != getattr(llm, 'temperature', None):
        cfg = get_effective_config()
        cfg['temperature'] = temperature
        if isinstance(llm, MockLLM):
            temp_llm = MockLLM()
            temp_llm.temperature = temperature
        else:
            temp_llm = ChatOpenAI(
                api_key=cfg["api_key"],
                base_url=cfg["base_url"],
                model=cfg["model_name"],
                temperature=temperature,
                timeout=cfg["timeout"],
            )
        llm = temp_llm

    # 调用（带重试、缓存、熔断）
    result = _invoke_llm_with_retry(llm, messages, use_cache=use_cache, cache_ttl=cache_ttl)

    content = result.content if hasattr(result, 'content') else str(result)

    # JSON 模式：清理 markdown 代码块标记
    if json_mode:
        content = content.strip()
        # 移除 ```json 和 ``` 标记
        if content.startswith("```json"):
            content = content[7:]
        elif content.startswith("```"):
            content = content[3:]

        if content.endswith("```"):
            content = content[:-3]

        content = content.strip()

    return content


def batch_llm_invoke(
    requests: List[Tuple[str, str]],
    temperature: float = 0.1,
    use_cache: bool = True,
) -> List[str]:
    """
    批量 LLM 调用（串行执行，复用同一个 LLM 实例）

    Args:
        requests: [(system_prompt, user_prompt), ...] 列表

    Returns:
        响应内容列表
    """
    results = []
    llm = get_llm()

    for system_prompt, user_prompt in requests:
        try:
            content = llm_invoke(
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                temperature=temperature,
                use_cache=use_cache,
            )
            results.append(content)
        except Exception as e:
            logger.error(f"批量 LLM 调用失败: {e}")
            results.append("")

    return results


def get_llm_status() -> Dict[str, Any]:
    """
    获取 LLM 系统状态

    Returns:
        状态信息字典
    """
    cfg = get_effective_config()
    cb_status = llm_circuit_breaker.get_status()
    cache_stats = get_llm_cache().stats()

    return {
        "model": cfg["model_name"],
        "base_url": cfg["base_url"],
        "has_valid_key": bool(cfg["api_key"]) and cfg["api_key"] != "your_api_key_here",
        "circuit_breaker": cb_status,
        "cache_stats": cache_stats,
        "retry_policy": {
            "max_attempts": LLM_RETRY_POLICY.max_attempts,
            "base_delay": LLM_RETRY_POLICY.base_delay,
        }
    }


def clear_llm_cache() -> None:
    """清空 LLM 缓存"""
    get_llm_cache().clear()
    logger.info("🧹 LLM 缓存已清空")
