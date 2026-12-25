"""
LLM 工厂与异步结构化输出层 v3

改进点：
1. 移除手搓冗余缓存/全局竞态覆写，采用轻量线程安全配置 + 实例复用
2. 异步优先 (ainvoke / astream) + 结构化输出 Pydantic v2 强校验（带容错 JSON 修复兜底）
3. 支持按请求级覆盖提供商（无多用户串线）
4. MockLLM 兼容离线测试与 CI
"""
from __future__ import annotations

import json
import logging
import re
import threading
from typing import Any, Dict, List, Optional, Type, TypeVar

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage
from langchain_openai import ChatOpenAI
from pydantic import BaseModel

from config import settings

logger = logging.getLogger(__name__)

T = TypeVar("T", bound=BaseModel)

_PLACEHOLDERS = {"", "your_api_key_here", "your_llm_api_key_here"}
_cfg_lock = threading.Lock()
_runtime_overrides: Dict[str, Any] = {}
_llm_cache: Dict[tuple, BaseChatModel] = {}


class MockLLM:
    """离线测试与无 Key 演示兜底模型"""

    def __init__(self):
        self.model_name = "mock-llm"
        self.temperature = 0.0

    def bind_tools(self, tools, **kwargs):
        return self

    def with_structured_output(self, schema: Type[T], **kwargs):
        raise NotImplementedError("MockLLM uses JSON fallback")

    def invoke(self, messages: List[BaseMessage], **kwargs) -> AIMessage:
        joined = "\n".join(str(getattr(m, "content", m)) for m in messages)
        # 仅取第一条 HumanMessage 的用户提问做关键词匹配，避免被 JSON Schema 英文词误触
        user_only = ""
        for m in messages:
            if isinstance(m, HumanMessage):
                user_only = str(m.content)
                break
        if "意图分类" in joined or "RouteDecision" in joined:
            if re.search(r"(^|[\s，,。！!])(你好|嗨|hello|hi)([\s，,。！!]|$)", user_only.lower()):
                payload = {"intent": "chit_chat", "reasoning": "闲聊问候"}
            elif any(w in user_only for w in ("全面", "深度", "归因", "多维")):
                payload = {
                    "intent": "deep_analysis",
                    "reasoning": "需要多维度拆解归因",
                    "sub_questions": ["各州订单量排名", "各州准时送达率对比", "各品类营收 Top 10"],
                }
            elif "表结构" in user_only or "有哪些表" in user_only:
                payload = {"intent": "schema_query", "reasoning": "查询元数据"}
            else:
                payload = {"intent": "sql_query", "reasoning": "业务 SQL 查询"}
            return AIMessage(content=json.dumps(payload, ensure_ascii=False))

        if "SQL" in joined and ("sql" in joined.lower()):
            payload = {
                "sql": (
                    "SELECT c.customer_state, COUNT(DISTINCT o.order_id) AS order_count "
                    "FROM olist_customers c JOIN olist_orders o ON c.customer_id = o.customer_id "
                    "GROUP BY c.customer_state ORDER BY order_count DESC LIMIT 10"
                ),
                "explanation": "按客户所在州统计订单量 Top 10",
                "assumptions": [],
                "used_metrics": ["各州订单量与客户分布"],
                "tables": ["olist_customers", "olist_orders"],
            }
            return AIMessage(content=json.dumps(payload, ensure_ascii=False))

        return AIMessage(
            content=json.dumps(
                {
                    "executive_summary": "离线 Mock 分析完成，圣保罗州 (SP) 订单规模领先。",
                    "key_findings": ["SP 为核心订单来源州"],
                    "recommendations": ["配置真实 LLM_API_KEY 以启用完整分析"],
                    "follow_up_questions": ["各州准时送达率是多少？", "热销品类 Top 10 有哪些？"],
                    "markdown_report": "### 分析摘要\n\n当前运行于 **Mock 模式**，请在 `backend/.env` 配置 `LLM_API_KEY`。",
                    "charts": [],
                },
                ensure_ascii=False,
            )
        )

    async def ainvoke(self, messages: List[BaseMessage], **kwargs) -> AIMessage:
        return self.invoke(messages, **kwargs)


def get_effective_config(overrides: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    with _cfg_lock:
        cfg = {
            "api_key": settings.LLM_API_KEY,
            "base_url": settings.LLM_BASE_URL,
            "model_name": settings.LLM_MODEL_NAME,
            "temperature": settings.LLM_TEMPERATURE,
            "timeout": settings.LLM_TIMEOUT,
            "max_retries": settings.LLM_MAX_RETRIES,
        }
        cfg.update(_runtime_overrides)
    if overrides:
        cfg.update({k: v for k, v in overrides.items() if v is not None and v != ""})
    return cfg


def configure_llm(
    api_key: Optional[str] = None,
    base_url: Optional[str] = None,
    model_name: Optional[str] = None,
    temperature: Optional[float] = None,
    embedding_api_key: Optional[str] = None,
    embedding_base_url: Optional[str] = None,
    embedding_model: Optional[str] = None,
) -> None:
    with _cfg_lock:
        if api_key is not None and api_key.strip():
            _runtime_overrides["api_key"] = api_key.strip()
            settings.LLM_API_KEY = api_key.strip()
        if base_url is not None and base_url.strip():
            clean_url = base_url.strip().rstrip("/")
            _runtime_overrides["base_url"] = clean_url
            settings.LLM_BASE_URL = clean_url
        if model_name is not None and model_name.strip():
            _runtime_overrides["model_name"] = model_name.strip()
            settings.LLM_MODEL_NAME = model_name.strip()
        if temperature is not None:
            t_val = max(0.0, min(2.0, float(temperature)))
            _runtime_overrides["temperature"] = t_val
            settings.LLM_TEMPERATURE = t_val
        if embedding_api_key is not None and embedding_api_key.strip():
            settings.EMBEDDING_API_KEY = embedding_api_key.strip()
        if embedding_base_url is not None:
            settings.EMBEDDING_BASE_URL = embedding_base_url.strip().rstrip("/")
        if embedding_model is not None and embedding_model.strip():
            settings.EMBEDDING_MODEL = embedding_model.strip()
        _llm_cache.clear()
    logger.info(f"🔄 LLM 配置已更新: model={get_effective_config()['model_name']}")


def mask_api_key(key: str) -> str:
    clean = (key or "").strip()
    if not clean or clean in _PLACEHOLDERS:
        return ""
    if len(clean) <= 8:
        return clean[:2] + "••••"
    return f"{clean[:4]}••••{clean[-4:]}"


def get_llm(
    *,
    temperature: Optional[float] = None,
    overrides: Optional[Dict[str, Any]] = None,
) -> BaseChatModel:
    cfg = get_effective_config(overrides)
    if temperature is not None:
        cfg["temperature"] = temperature

    api_key = (cfg.get("api_key") or "").strip()
    if api_key in _PLACEHOLDERS:
        return MockLLM()  # type: ignore[return-value]

    key = (cfg["api_key"], cfg["base_url"], cfg["model_name"], float(cfg["temperature"]), int(cfg["timeout"]))
    with _cfg_lock:
        cached = _llm_cache.get(key)
        if cached is not None:
            return cached
        instance = ChatOpenAI(
            api_key=cfg["api_key"],
            base_url=cfg["base_url"],
            model=cfg["model_name"],
            temperature=cfg["temperature"],
            timeout=cfg["timeout"],
            max_retries=cfg["max_retries"],
            stream_usage=True,
        )
        _llm_cache[key] = instance
        return instance


def extract_json_object(raw_text: str) -> Optional[str]:
    """从 LLM 文本中稳健提取最外层 JSON 对象（容忍思维链、代码块与尾随文本）"""
    text = (raw_text or "").strip()
    if not text:
        return None
    fenced = re.search(r"```(?:json)?\s*\n(.*?)```", text, re.DOTALL | re.IGNORECASE)
    if fenced:
        candidate = fenced.group(1).strip()
        if candidate.startswith("{"):
            return candidate
    start = text.find("{")
    if start < 0:
        return None
    depth = 0
    in_string = False
    escape = False
    for idx in range(start, len(text)):
        ch = text[idx]
        if escape:
            escape = False
            continue
        if ch == "\\" and in_string:
            escape = True
            continue
        if ch == '"':
            in_string = not in_string
            continue
        if not in_string:
            if ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    return text[start : idx + 1]
    return None


def _token_usage_from_msg(msg: Any) -> int:
    meta = getattr(msg, "response_metadata", None) or {}
    usage = meta.get("token_usage") or meta.get("usage") or {}
    if isinstance(usage, dict):
        return int(usage.get("total_tokens") or 0)
    usage_meta = getattr(msg, "usage_metadata", None) or {}
    if isinstance(usage_meta, dict):
        return int(usage_meta.get("total_tokens") or 0)
    return 0


async def ainvoke_structured(
    schema: Type[T],
    messages: List[BaseMessage],
    *,
    temperature: Optional[float] = None,
    overrides: Optional[Dict[str, Any]] = None,
) -> tuple[T, int]:
    """
    先尝试原生 with_structured_output(schema)，
    若提供商不支持则自动降级为 JSON Schema 提示 + 提取 + Pydantic v2 校验（最多 1 次修复）。
    返回 (validated_model, total_tokens)。
    """
    llm = get_llm(temperature=temperature, overrides=overrides)
    total_tokens = 0

    if not isinstance(llm, MockLLM):
        try:
            structured = llm.with_structured_output(schema, include_raw=True)
            res = await structured.ainvoke(messages)
            raw_msg = res.get("raw")
            total_tokens += _token_usage_from_msg(raw_msg)
            parsed = res.get("parsed")
            if parsed is not None:
                return (parsed if isinstance(parsed, schema) else schema.model_validate(parsed)), total_tokens
        except Exception as exc:
            logger.debug(f"原生 structured_output 回退至 JSON 解析 ({schema.__name__}): {exc}")

    # 降级：追加严格 JSON Schema 指导并做 Pydantic 校验
    schema_hint = json.dumps(schema.model_json_schema(), ensure_ascii=False)
    augmented = list(messages) + [
        HumanMessage(
            content=(
                "请严格仅输出一个符合如下 JSON Schema 的合法 JSON 对象（不要输出多余解释）：\n"
                f"{schema_hint}"
            )
        )
    ]

    last_error = ""
    for attempt in range(2):
        resp = await llm.ainvoke(augmented)
        total_tokens += _token_usage_from_msg(resp)
        raw = resp.content if hasattr(resp, "content") else str(resp)
        # 清理 <think>...</think> 推理标签
        raw = re.sub(r"<think>.*?</think>", "", raw, flags=re.DOTALL).strip()
        json_str = extract_json_object(raw) or raw
        try:
            data = json.loads(json_str)
            return schema.model_validate(data), total_tokens
        except Exception as exc:
            last_error = str(exc)
            if attempt == 0:
                augmented = augmented + [
                    AIMessage(content=raw[:2000]),
                    HumanMessage(content=f"JSON 校验失败：{last_error}。请仅输出修正后的合法 JSON 对象。"),
                ]

    raise ValueError(f"结构化输出解析失败 ({schema.__name__}): {last_error}")


def get_llm_status() -> Dict[str, Any]:
    cfg = get_effective_config()
    api_key = (cfg.get("api_key") or "").strip()
    emb_key, emb_base, emb_model = settings.effective_embedding_config
    rr_key, rr_base, rr_model = settings.effective_rerank_config
    return {
        "model": cfg["model_name"],
        "base_url": cfg["base_url"],
        "has_valid_key": api_key not in _PLACEHOLDERS,
        "embedding_enabled": bool(emb_key and emb_base),
        "embedding_model": emb_model if emb_key else None,
        "rerank_enabled": bool(rr_key and rr_base),
        "rerank_model": rr_model if rr_key else None,
    }


def clear_llm_cache() -> None:
    with _cfg_lock:
        _llm_cache.clear()
