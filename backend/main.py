"""
Auto-BI v3 智能业务数据分析工作站 — FastAPI 后端
统一 LangGraph 1.0+ 运行时 · DuckDB · SQLGlot AST 护栏 · Hybrid RAG · FastMCP · 可观测性
"""
from __future__ import annotations

import json
import logging
import os
import time
import uuid
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Optional

from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from agents.llm_setup import configure_llm, get_effective_config, get_llm_status, mask_api_key
from config import env_path as BACKEND_ENV_PATH, settings
from agents.runtime import close_unified_graph, get_unified_graph
from agents.state import new_turn_reset_fields
from auth_database import init_auth_db, migrate_users_from_business_db_if_needed
from chat_database import get_chat_db, init_chat_db
from database import init_db
from models.user import User
from routers import auth, chat_history, omni_data, pet
from routers.auth import get_user_from_token, require_admin
from services.chat_history_service import (
    append_assistant_message,
    append_user_message,
    get_or_create_session,
    load_recent_history,
)
from services.code_sandbox import _check_docker_sandbox_available, start_cleanup_thread
from services.duckdb_engine import duckdb_engine
from services.rag_service import rag_service
from services.semantic_layer import semantic_layer
from services.tracing import trace_store

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s")
logger = logging.getLogger(__name__)


class HistoryItem(BaseModel):
    role: str
    query: str = ""
    sql_query: Optional[str] = None
    insights: Optional[str] = None


class AnalysisRequest(BaseModel):
    query: str
    context: str = ""
    history: list[HistoryItem] = Field(default_factory=list)
    chart_preferences: str = "auto"
    session_id: Optional[str] = None
    workspace_mode: str = "warehouse"
    allow_web_search: bool = False


class GoldenSQLRequest(BaseModel):
    question: str
    sql: str
    dataset: str = "olist"
    notes: str = ""


class LLMSettingsRequest(BaseModel):
    provider: str
    api_key: str = ""
    base_url: str = ""
    model_name: str = ""
    temperature: Optional[float] = None
    embedding_api_key: str = ""
    embedding_base_url: str = ""
    embedding_model: str = ""
    persist_to_env: bool = True


AVAILABLE_PROVIDERS = {
    "siliconflow": {
        "name": "SiliconFlow (硅基流动)",
        "base_url": "https://api.siliconflow.cn/v1",
        "default_model": "Pro/MiniMaxAI/MiniMax-M2.5",
        "models": ["Pro/MiniMaxAI/MiniMax-M2.5", "deepseek-ai/DeepSeek-V3", "Qwen/Qwen2.5-72B-Instruct"],
    },
    "deepseek": {
        "name": "DeepSeek 官方",
        "base_url": "https://api.deepseek.com/v1",
        "default_model": "deepseek-chat",
        "models": ["deepseek-chat", "deepseek-reasoner"],
    },
    "zhipu": {
        "name": "Zhipu AI (智谱)",
        "base_url": "https://open.bigmodel.cn/api/paas/v4",
        "default_model": "glm-4-flash",
        "models": ["glm-4-flash", "glm-4-plus", "glm-4-air"],
    },
    "qwen": {
        "name": "Qwen (阿里百炼)",
        "base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1",
        "default_model": "qwen-plus",
        "models": ["qwen-plus", "qwen-max", "qwen-turbo"],
    },
    "moonshot": {
        "name": "Moonshot (Kimi)",
        "base_url": "https://api.moonshot.cn/v1",
        "default_model": "moonshot-v1-8k",
        "models": ["moonshot-v1-8k", "moonshot-v1-32k"],
    },
    "openai": {
        "name": "OpenAI",
        "base_url": "https://api.openai.com/v1",
        "default_model": "gpt-4o-mini",
        "models": ["gpt-4o-mini", "gpt-4o", "o3-mini"],
    },
    "openrouter": {
        "name": "OpenRouter",
        "base_url": "https://openrouter.ai/api/v1",
        "default_model": "openai/gpt-4o-mini",
        "models": ["openai/gpt-4o-mini", "anthropic/claude-3.5-sonnet", "deepseek/deepseek-chat"],
    },
}


def _persist_env_updates(updates: dict[str, str]) -> bool:
    """原子更新 backend/.env 中的指定键，保留其它注释与配置项"""
    if not updates:
        return False
    lines: list[str] = []
    if os.path.exists(BACKEND_ENV_PATH):
        with open(BACKEND_ENV_PATH, "r", encoding="utf-8") as f:
            lines = f.read().splitlines()
    remaining = dict(updates)
    new_lines: list[str] = []
    for line in lines:
        stripped = line.strip()
        replaced = False
        if stripped and not stripped.startswith("#") and "=" in line:
            key = line.split("=", 1)[0].strip()
            if key in remaining:
                val = remaining.pop(key).replace("\r", "").replace("\n", "")
                new_lines.append(f"{key}={val}")
                replaced = True
        if not replaced:
            new_lines.append(line)
    for key, val in remaining.items():
        clean_val = val.replace("\r", "").replace("\n", "")
        new_lines.append(f"{key}={clean_val}")

    tmp_path = f"{BACKEND_ENV_PATH}.{uuid.uuid4().hex[:6]}.tmp"
    with open(tmp_path, "w", encoding="utf-8") as f:
        f.write("\n".join(new_lines) + "\n")
    try:
        os.chmod(tmp_path, 0o600)
    except OSError:
        pass
    os.replace(tmp_path, BACKEND_ENV_PATH)
    return True


def _validate_base_url(url: str) -> str:
    clean = (url or "").strip().rstrip("/")
    if not clean:
        raise HTTPException(status_code=400, detail="Base URL 不能为空")
    if not (clean.startswith("https://") or clean.startswith("http://")):
        raise HTTPException(status_code=400, detail="Base URL 必须以 https:// 或 http:// 开头")
    low = clean.lower()
    if "169.254.169.254" in low or "metadata.google" in low:
        raise HTTPException(status_code=400, detail="禁止访问云元数据地址")
    return clean


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("🚀 Auto-BI v3 后端启动中...")
    init_db()
    init_auth_db()
    migrate_users_from_business_db_if_needed()
    init_chat_db()
    try:
        synced = rag_service.init_knowledge_base()
        logger.info(f"✅ Hybrid RAG 知识库就绪: {synced} 条")
    except Exception as exc:
        logger.warning(f"⚠️ RAG 初始化失败（将仅用本地 BM25）: {exc}")
    await get_unified_graph()
    start_cleanup_thread(interval=120.0)
    logger.info(
        f"✅ 就绪 | 数仓引擎={duckdb_engine.engine_name} | "
        f"Docker沙箱={_check_docker_sandbox_available()} | "
        f"SemanticMetrics={len(semantic_layer.metrics)}"
    )
    yield
    await close_unified_graph()
    logger.info("🛑 Auto-BI v3 已关闭")


app = FastAPI(
    title="Auto-BI v3 智能数据分析工作站",
    description="LangGraph 1.0+ · DuckDB · SQLGlot · Hybrid RAG · FastMCP",
    version="0.3.0",
    lifespan=lifespan,
)

app.include_router(auth.router)
app.include_router(chat_history.router)
app.include_router(omni_data.router)
app.include_router(pet.router)

static_dir = os.path.join(os.path.dirname(__file__), "static")
os.makedirs(os.path.join(static_dir, "avatars"), exist_ok=True)
app.mount("/static", StaticFiles(directory=static_dir), name="static")

_cors_raw = os.getenv("CORS_ORIGINS", "*").strip()
_cors_origins = [o.strip() for o in _cors_raw.split(",") if o.strip()] or ["*"]
_cors_credentials = _cors_origins != ["*"]
app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins,
    allow_credentials=_cors_credentials,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health", tags=["系统"])
async def health_check():
    return {
        "status": "healthy",
        "version": "0.3.0",
        "engine": duckdb_engine.engine_name,
        "duckdb_ready": duckdb_engine.is_ready,
        "sandbox_mode": "docker" if _check_docker_sandbox_available() else "subprocess_hardened",
        "semantic_metrics": len(semantic_layer.metrics),
        "llm": get_llm_status(),
        "timestamp": datetime.now().isoformat(),
    }


@app.get("/api/semantic/overview", tags=["语义层"])
async def get_semantic_overview():
    overview = semantic_layer.get_full_overview()
    profile = duckdb_engine.get_warehouse_profile()
    row_map = {t["name"]: t["row_count"] for t in profile.get("tables", [])}
    for tbl in overview["tables"]:
        tbl["row_count"] = row_map.get(tbl["name"])
    overview["engine"] = profile["engine"]
    overview["duckdb_ready"] = profile.get("ready", False)
    return overview


@app.post("/api/analyze", tags=["分析"])
async def analyze(
    request: AnalysisRequest,
    current_user: User = Depends(get_user_from_token),
    chat_db: Session = Depends(get_chat_db),
):
    if not request.query or not request.query.strip():
        raise HTTPException(status_code=400, detail="分析需求不能为空")

    t0 = time.perf_counter()
    session = get_or_create_session(chat_db, current_user.id, request.session_id, request.query)
    history = load_recent_history(chat_db, current_user.id, session.id, limit=6)
    if not history and request.history:
        history = [h.model_dump() for h in request.history]
    append_user_message(chat_db, session, request.query)

    thread_id = session.id or f"th_{uuid.uuid4().hex[:12]}"
    trace_run = trace_store.start_trace(
        query=request.query, mode=request.workspace_mode, session_id=session.id, user_id=current_user.id
    )
    graph = await get_unified_graph()
    initial_state = {
        **new_turn_reset_fields(),
        "query": request.query,
        "original_query": request.query,
        "workspace_mode": request.workspace_mode,
        "history": history,
        "chart_preferences": request.chart_preferences,
        "user_id": current_user.id,
        "session_id": session.id,
        "allow_web_search": request.allow_web_search,
        "skip_report_llm": False,
        "selected_files": [],
    }

    try:
        final_state = await graph.ainvoke(
            initial_state,
            config={"configurable": {"thread_id": thread_id}, "recursion_limit": 25},
        )
        sql_error = final_state.get("sql_error")
        sql_rows = final_state.get("sql_result") or []
        ok = not bool(sql_error and not sql_rows and not final_state.get("sub_results"))
        payload = {
            "success": ok,
            "message": "分析完成" if ok else f"未完成查询: {sql_error}",
            "data": {
                "intent": final_state.get("intent"),
                "sql_query": final_state.get("sql_query"),
                "sql_error": sql_error,
                "sql_columns": final_state.get("sql_columns") or [],
                "sql_rows": sql_rows[:100],
                "engine_used": final_state.get("engine_used"),
                "guardrail_blocked": bool(final_state.get("guardrail_blocked")),
                "rag_hits": final_state.get("rag_hits") or [],
                "follow_up_questions": final_state.get("follow_up_questions") or [],
                "elapsed_ms": int((time.perf_counter() - t0) * 1000),
            },
            "charts": final_state.get("charts") or [],
            "insights": final_state.get("insights") or "",
            "session_id": session.id,
            "react_trace": final_state.get("trace_events") or [],
            "timestamp": datetime.now().isoformat(),
        }
        append_assistant_message(chat_db, session, payload, is_error=not ok)

        trace_run.intent = final_state.get("intent")
        trace_run.guardrail_blocked = bool(final_state.get("guardrail_blocked"))
        trace_run.rag_hits = len(final_state.get("rag_hits") or [])
        trace_run.total_tokens = int(final_state.get("total_tokens") or 0)
        trace_run.finish(status="ok" if ok else "error", error=sql_error if not ok else None)
        trace_store.save_trace(trace_run)
        return payload
    except Exception as exc:
        trace_run.finish(status="error", error=str(exc))
        trace_store.save_trace(trace_run)
        logger.error(f"分析失败: {exc}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(exc))


@app.post("/api/analyze/stream", tags=["分析"])
async def analyze_stream(
    request: AnalysisRequest,
    current_user: User = Depends(get_user_from_token),
    chat_db: Session = Depends(get_chat_db),
):
    omni_req = omni_data.AnalyzeRequest(
        query=request.query,
        files=[],
        mode="analysis",
        workspace_mode=request.workspace_mode or "warehouse",
        allow_web_search=request.allow_web_search,
        session_id=request.session_id,
    )
    session = get_or_create_session(chat_db, current_user.id, request.session_id, request.query)
    history = load_recent_history(chat_db, current_user.id, session.id, limit=6)
    append_user_message(chat_db, session, request.query)
    return StreamingResponse(
        omni_data.run_unified_sse(omni_req, user_id=current_user.id, session_id=session.id, history=history),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


# ──────────── Golden SQL 飞轮 ────────────

@app.post("/api/feedback/golden-sql", tags=["反馈飞轮"])
async def save_golden_sql(
    req: GoldenSQLRequest,
    current_user: User = Depends(get_user_from_token),
):
    from services.sql_guardrail import validate_and_rewrite_sql

    guard = validate_and_rewrite_sql(
        req.sql,
        read_dialect=duckdb_engine.engine_name,
        target_dialect=duckdb_engine.engine_name,
        max_rows=500,
    )
    if not guard.ok:
        raise HTTPException(status_code=400, detail=f"仅允许保存通过安全校验的只读 SQL: {'；'.join(guard.errors)}")
    entry = rag_service.add_golden_sql(
        question=req.question,
        sql=guard.sql,
        dataset=req.dataset,
        notes=req.notes or f"approved_by:{current_user.username}",
    )
    return {"success": True, "entry": entry}


@app.get("/api/feedback/golden-sql", tags=["反馈飞轮"])
async def list_golden_sql(admin: User = Depends(require_admin)):
    return {"items": rag_service.list_golden_sql()}


# ──────────── Observability & Eval Metrics (Admin) ────────────

@app.get("/api/metrics/summary", tags=["可观测性"])
async def metrics_summary(admin: User = Depends(require_admin)):
    return trace_store.get_summary()


@app.get("/api/metrics/traces", tags=["可观测性"])
async def metrics_traces(limit: int = 30, admin: User = Depends(require_admin)):
    return {"traces": trace_store.list_traces(limit=limit)}


# ──────────── LLM Settings ────────────

@app.get("/api/settings/llm", tags=["设置"])
async def get_llm_settings(admin: User = Depends(require_admin)):
    cfg = get_effective_config()
    current_provider = "custom"
    for key, p in AVAILABLE_PROVIDERS.items():
        if cfg["base_url"].rstrip("/") == p["base_url"].rstrip("/"):
            current_provider = key
            break
    raw_key = (cfg.get("api_key") or "").strip()
    has_key = bool(raw_key) and raw_key not in {"", "your_api_key_here", "your_llm_api_key_here"}
    emb_key = (settings.EMBEDDING_API_KEY or "").strip()
    has_emb_key = bool(emb_key) and emb_key not in {"", "your_api_key_here", "your_llm_api_key_here"}
    return {
        "current": {
            "provider": current_provider,
            "base_url": cfg["base_url"],
            "model": cfg["model_name"],
            "temperature": cfg.get("temperature", 0.1),
            "has_key": has_key,
            "key_preview": mask_api_key(raw_key) if has_key else "",
            "embedding_base_url": settings.EMBEDDING_BASE_URL or "",
            "embedding_model": settings.EMBEDDING_MODEL or "BAAI/bge-m3",
            "has_embedding_key": has_emb_key,
            "embedding_key_preview": mask_api_key(emb_key) if has_emb_key else "",
        },
        "providers": AVAILABLE_PROVIDERS,
    }


@app.post("/api/settings/llm", tags=["设置"])
async def update_llm_settings(
    req: LLMSettingsRequest,
    admin: User = Depends(require_admin),
):
    current = get_effective_config()
    if req.provider == "custom":
        base_url = _validate_base_url(req.base_url or current["base_url"])
        model_name = (req.model_name or "").strip()
        if not model_name:
            raise HTTPException(status_code=400, detail="自定义模式需要填写模型名称 (model_name)")
    elif req.provider in AVAILABLE_PROVIDERS:
        p = AVAILABLE_PROVIDERS[req.provider]
        base_url = _validate_base_url(req.base_url or p["base_url"])
        model_name = (req.model_name or p["default_model"]).strip()
    else:
        raise HTTPException(status_code=400, detail=f"未知提供商: {req.provider}")

    new_key = req.api_key.strip()
    effective_key = new_key or (current.get("api_key") or "").strip()
    if not effective_key or effective_key in {"your_api_key_here", "your_llm_api_key_here"}:
        raise HTTPException(status_code=400, detail="请填写有效的 API Key")

    emb_base = req.embedding_base_url.strip()
    if emb_base:
        emb_base = _validate_base_url(emb_base)

    configure_llm(
        api_key=new_key or None,
        base_url=base_url,
        model_name=model_name,
        temperature=req.temperature,
        embedding_api_key=req.embedding_api_key.strip() or None,
        embedding_base_url=emb_base if req.embedding_base_url else None,
        embedding_model=req.embedding_model.strip() or None,
    )

    # 热重载 RAG Embedding 客户端（解决启动时无 Key 导致 ChromaDB 永不启用问题）
    emb_ready = rag_service.reload_embedding_client()

    persisted = False
    if req.persist_to_env:
        env_updates = {
            "LLM_BASE_URL": base_url,
            "LLM_MODEL_NAME": model_name,
        }
        if new_key:
            env_updates["LLM_API_KEY"] = new_key
        if req.temperature is not None:
            env_updates["LLM_TEMPERATURE"] = str(max(0.0, min(2.0, float(req.temperature))))
        if req.embedding_api_key.strip():
            env_updates["EMBEDDING_API_KEY"] = req.embedding_api_key.strip()
        if emb_base:
            env_updates["EMBEDDING_BASE_URL"] = emb_base
        if req.embedding_model.strip():
            env_updates["EMBEDDING_MODEL"] = req.embedding_model.strip()
        persisted = _persist_env_updates(env_updates)

    cfg = get_effective_config()
    return {
        "success": True,
        "persisted": persisted,
        "message": f"已保存并切换至 {AVAILABLE_PROVIDERS.get(req.provider, {}).get('name', req.provider)}（{model_name}）"
        + ("，已写入 backend/.env" if persisted else "（仅当前进程生效）"),
        "config": {
            "base_url": cfg["base_url"],
            "model": cfg["model_name"],
            "temperature": cfg["temperature"],
            "has_key": True,
            "key_preview": mask_api_key(cfg["api_key"]),
            "embedding_ready": emb_ready,
        },
    }


@app.post("/api/settings/llm/test", tags=["设置"])
async def test_llm_connection(
    req: LLMSettingsRequest,
    admin: User = Depends(require_admin),
):
    import httpx

    current = get_effective_config()
    if req.provider in AVAILABLE_PROVIDERS:
        p = AVAILABLE_PROVIDERS[req.provider]
        base_url = _validate_base_url(req.base_url or p["base_url"])
        model_name = (req.model_name or p["default_model"]).strip()
    else:
        base_url = _validate_base_url(req.base_url or current["base_url"])
        model_name = (req.model_name or current["model_name"]).strip()

    api_key = req.api_key.strip() or (current.get("api_key") or "").strip()
    if not api_key or api_key in {"your_api_key_here", "your_llm_api_key_here"}:
        return {"ok": False, "latency_ms": 0, "message": "未填写 API Key，无法测试连接"}

    t0 = time.perf_counter()
    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(
                f"{base_url}/chat/completions",
                headers=headers,
                json={
                    "model": model_name,
                    "messages": [{"role": "user", "content": "ping"}],
                    "max_tokens": 5,
                    "temperature": 0,
                },
            )
        latency_ms = int((time.perf_counter() - t0) * 1000)
        if resp.status_code == 200:
            return {
                "ok": True,
                "status_code": 200,
                "latency_ms": latency_ms,
                "message": f"连接成功 · 模型 {model_name} 响应正常（{latency_ms}ms）",
            }
        snippet = resp.text[:220]
        if resp.status_code == 401:
            msg = "鉴权失败（401）：API Key 无效或已过期"
        elif resp.status_code == 404:
            msg = f"接口或模型不存在（404）：请检查 Base URL 与模型名 {model_name}"
        else:
            msg = f"请求返回 {resp.status_code}：{snippet}"
        return {"ok": False, "status_code": resp.status_code, "latency_ms": latency_ms, "message": msg}
    except Exception as exc:
        latency_ms = int((time.perf_counter() - t0) * 1000)
        return {"ok": False, "status_code": 0, "latency_ms": latency_ms, "message": f"网络错误：{exc}"}


@app.exception_handler(HTTPException)
async def http_exception_handler(request, exc):
    return JSONResponse(
        status_code=exc.status_code,
        content={"success": False, "message": exc.detail, "timestamp": datetime.now().isoformat()},
    )


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("main:app", host="0.0.0.0", port=8000, log_level="info")
