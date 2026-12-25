"""
Auto-BI 智能业务数据分析工作站 - FastAPI 后端 v0.2.0
纯异步架构，支持多智能体编排与 LangGraph 工作流
"""
import json
import logging
import asyncio
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Optional

from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from database import init_db
from auth_database import init_auth_db, migrate_users_from_business_db_if_needed
from chat_database import get_chat_db, init_chat_db
from agents.graph import app_graph
from agents.llm_setup import configure_llm, get_effective_config
from models.user import User
from routers.auth import get_user_from_token
from services.chat_history_service import (
    append_assistant_message,
    append_assistant_message_by_session_id,
    append_user_message,
    get_or_create_session,
    load_recent_history,
)
from services.data_profiler import data_profiler as profiler
from services.code_sandbox import start_cleanup_thread
from services.rag_service import rag_service
from services.pet import pet_service

# ============ 日志 ============
logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s")
logger = logging.getLogger(__name__)

# 节点 → 前端进度消息映射
NODE_STATUS_MAP = {
    "router_node":    "🔍 正在分析查询意图...",
    "rag_node":       "📚 正在检索业务指标字典...",
    "web_search_node": "🌐 正在联网搜集资料...",
    "text2sql_node":  "✍️ AI 正在生成 SQL 查询...",
    "validator_node": "🔎 AI 正在验证 SQL 正确性...",
    "executor_node":  "⚡ 正在数据库执行查询...",
    "analyst_node":   "📊 正在生成可视化图表与洞察...",
    "schema_node":    "📋 正在获取数据库结构...",
}

# ============ 数据模型 ============
class HistoryItem(BaseModel):
    role: str = Field(..., description="user 或 assistant")
    query: str = Field(default="", description="用户问题")
    sql_query: Optional[str] = None
    insights: Optional[str] = None

class AnalysisRequest(BaseModel):
    query: str = Field(..., description="自然语言分析需求")
    context: str = Field(default="", description="可选的上下文信息")
    history: list[HistoryItem] = Field(default_factory=list, description="多轮对话历史")
    chart_preferences: str = Field(default="auto", description="图表偏好: bar/line/pie/auto")
    session_id: Optional[str] = Field(default=None, description="聊天会话 ID；为空时自动创建新会话")


class ChartConfig(BaseModel):
    type: str = Field(..., description="图表类型")
    title: str = Field(..., description="图表标题")
    xAxis: dict = Field(default_factory=dict)
    yAxis: dict = Field(default_factory=dict)
    series: list = Field(default_factory=list)
    tooltip: dict = Field(default_factory=dict)
    legend: dict = Field(default_factory=dict)


class AnalysisResponse(BaseModel):
    success: bool
    message: str
    data: dict = Field(default_factory=dict)
    charts: list[ChartConfig] = Field(default_factory=list)
    insights: str = ""
    session_id: Optional[str] = None
    timestamp: str = Field(default_factory=lambda: datetime.now().isoformat())
    react_trace: Optional[list] = None


class HealthStatus(BaseModel):
    status: str
    timestamp: str
    version: str


# ============ FastAPI 应用 ============
@asynccontextmanager
async def lifespan(app: FastAPI):
    """启动时：初始化数据库 + 数据画像 + 加载样本数据"""
    logger.info("🚀 Auto-BI 后端启动中...")
    init_db()
    init_auth_db()
    migrate_users_from_business_db_if_needed()
    init_chat_db()
    profiler.profile()
    try:
        synced = rag_service.init_knowledge_base()
        logger.info(f"✅ RAG 知识库就绪，同步向量条目 {synced} 条")
    except Exception as e:
        logger.warning(f"⚠️ RAG 知识库同步失败（非致命，将使用兜底上下文）: {e}")

    # 启动后台清理（每2分钟检查过期用户目录，30分钟无活动即清理）
    start_cleanup_thread(interval=120.0)
    logger.info("✅ 数据画像就绪")
    yield
    logger.info("🛑 Auto-BI 后端关闭中...")


from routers import auth
from routers import chat_history
from routers import omni_data
from routers import pet

app = FastAPI(
    title="Auto-BI 智能业务数据分析工作站",
    description="基于大语言模型和多智能体编排的数据分析系统",
    version="0.2.0",
    lifespan=lifespan,
)

app.include_router(auth.router)
app.include_router(chat_history.router)
app.include_router(omni_data.router)
app.include_router(pet.router)

# 提供静态文件（头像等）
import os
static_dir = os.path.join(os.path.dirname(__file__), "static")
os.makedirs(os.path.join(static_dir, "avatars"), exist_ok=True)
app.mount("/static", StaticFiles(directory=static_dir), name="static")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class LLMSettingsRequest(BaseModel):
    provider: str = Field(..., description="提供商标识: siliconflow / zhipu / custom")
    api_key: str = Field(default="", description="自定义 API Key（custom 模式下必填）")
    base_url: str = Field(default="", description="自定义 Base URL（custom 模式下必填）")
    model_name: str = Field(default="", description="自定义模型名（custom 模式下必填）")


AVAILABLE_PROVIDERS = {
    "nvidia": {
        "name": "NVIDIA NIM (Z-ai GLM-5.1)",
        "base_url": "https://integrate.api.nvidia.com/v1",
        "default_model": "glm-5.1",
    },
    "siliconflow": {
        "name": "SiliconFlow (硅基流动)",
        "base_url": "https://api.siliconflow.cn/v1",
        "default_model": "Pro/MiniMaxAI/MiniMax-M2.5",
    },
    "zhipu": {
        "name": "Zhipu AI (智谱·免费)",
        "base_url": "https://open.bigmodel.cn/api/paas/v4/",
        "default_model": "GLM-4.7-Flash",
    },
}


# ============ 辅助 ============
def _build_graph_state(request: AnalysisRequest, history_override: Optional[list[dict]] = None) -> dict:
    """将请求参数转为 LangGraph 初始状态"""
    if history_override is not None:
        history_dicts = history_override
    else:
        history_dicts = []
        for h in request.history:
            history_dicts.append({
                "role": h.role,
                "query": h.query,
                "sql_query": h.sql_query,
                "insights": h.insights,
            })

    return {
        "query": request.query,
        "retry_count": 0,
        "history": history_dicts,
        "chart_preferences": request.chart_preferences,
        "react_trace": None,
    }


def _final_state_to_response(state: dict) -> dict:
    """将 LangGraph 最终状态转为统一响应格式"""
    if state.get("intent") == "chit_chat":
        return {
            "success": True,
            "message": "未触发数据分析链路。",
            "data": {"intent": "chit_chat"},
            "charts": [],
            "insights": "这是一个普通对话，没有触发数据分析。如需分析数据，请提出具体的业务问题。",
        }

    chart_dicts = state.get("charts", [])
    charts = []
    for c in chart_dicts:
        charts.append(ChartConfig(
            type=str(c.get("type", "bar")),
            title=str(c.get("title", "")),
            xAxis=c.get("xAxis", {}),
            yAxis=c.get("yAxis", {}),
            series=c.get("series", []),
            tooltip=c.get("tooltip", {}),
            legend=c.get("legend", {}),
        ))

    return {
        "success": True,
        "message": "数据分析完成!",
        "data": {
            "intent": state.get("intent"),
            "sql_query": state.get("sql_query"),
            "sql_error": state.get("sql_error"),
        },
        "charts": [c.dict() for c in charts],
        "insights": state.get("insights", "暂无分析摘要"),
        "react_trace": state.get("react_trace"),
    }


# ============ 路由 ============

@app.get("/health", response_model=HealthStatus, tags=["系统"])
async def health_check():
    return HealthStatus(status="healthy", timestamp=datetime.now().isoformat(), version="0.2.0")


@app.post("/api/analyze", response_model=AnalysisResponse, tags=["分析"])
async def analyze(
    request: AnalysisRequest,
    current_user: User = Depends(get_user_from_token),
    chat_db: Session = Depends(get_chat_db),
):
    """执行自然语言分析请求（同步接口）"""
    if not request.query or not request.query.strip():
        raise HTTPException(status_code=400, detail="分析需求不能为空")

    logger.info(f"📊 用户 {current_user.id} 分析请求: {request.query[:60]}...")

    session = get_or_create_session(chat_db, current_user.id, request.session_id, request.query)
    history = load_recent_history(chat_db, current_user.id, session.id, limit=6)
    if not history and request.history:
        history = _build_graph_state(request).get("history", [])
    append_user_message(chat_db, session, request.query)

    try:
        initial_state = _build_graph_state(request, history_override=history)
        final_state = app_graph.invoke(initial_state, {"recursion_limit": 15})
        result = _final_state_to_response(final_state)
        append_assistant_message(chat_db, session, result)

        # 宠物系统：分析完成后给宠物加经验（非阻塞）
        try:
            pet_result = pet_service.on_analysis_complete(chat_db, current_user.id, success=result["success"])
            if pet_result.get("success", False):
                result["pet_message"] = pet_result.get("message", "")
                if "special_event" in pet_result:
                    result["pet_special_event"] = pet_result["special_event"]
        except Exception as pet_err:
            logger.warning(f"⚠️ 宠物系统调用失败（非致命）: {pet_err}")

        return AnalysisResponse(**result, session_id=session.id)

    except Exception as e:
        logger.error(f"❌ 分析失败: {e}", exc_info=True)
        error_result = {
            "success": False,
            "message": str(e),
            "data": {},
            "charts": [],
            "insights": f"分析失败: {e}",
        }
        append_assistant_message(chat_db, session, error_result, is_error=True)
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/analyze/stream", tags=["分析"])
async def analyze_stream(
    request: AnalysisRequest,
    current_user: User = Depends(get_user_from_token),
    chat_db: Session = Depends(get_chat_db),
):
    """流式分析接口 — 通过 SSE 推送进度和结果"""
    if not request.query or not request.query.strip():
        raise HTTPException(status_code=400, detail="分析需求不能为空")

    session = get_or_create_session(chat_db, current_user.id, request.session_id, request.query)
    history = load_recent_history(chat_db, current_user.id, session.id, limit=6)
    if not history and request.history:
        history = _build_graph_state(request).get("history", [])
    append_user_message(chat_db, session, request.query)
    session_id = session.id
    user_id = current_user.id

    async def event_generator():
        initial_state = _build_graph_state(request, history_override=history)

        try:
            # 使用 astream 逐节点获取状态更新，并累积节点输出作为最终状态。
            # 旧实现这里还会再 ainvoke 一次完整图，等于每个流式请求跑两遍 LLM/SQL/图表，4C4G 机器很容易卡。
            final_state = dict(initial_state)
            async for step_state in app_graph.astream(initial_state, {"recursion_limit": 15}):
                # step_state is a dict mapping node_name -> node_output
                for node_name, output in step_state.items():
                    if isinstance(output, dict):
                        final_state.update(output)
                    status_msg = NODE_STATUS_MAP.get(node_name, f"⏳ 正在执行 {node_name}...")
                    yield f"data: {json.dumps({'type': 'status', 'message': status_msg, 'node': node_name, 'session_id': session_id})}\n\n"

            result = _final_state_to_response(final_state)
            append_assistant_message_by_session_id(user_id, session_id, result)

            # 宠物系统：分析完成后给宠物加经验
            pet_result = pet_service.on_analysis_complete(chat_db, user_id, success=result["success"])
            if pet_result.get("success", False):
                result["pet_message"] = pet_result.get("message", "")
                if "special_event" in pet_result:
                    result["pet_special_event"] = pet_result["special_event"]

            yield f"data: {json.dumps({'type': 'result', 'session_id': session_id, **result})}\n\n"

        except Exception as e:
            logger.error(f"❌ 流式分析失败: {e}", exc_info=True)
            error_result = {
                "success": False,
                "message": str(e),
                "data": {},
                "charts": [],
                "insights": f"分析失败: {e}",
            }
            try:
                append_assistant_message_by_session_id(user_id, session_id, error_result, is_error=True)
            except Exception:
                logger.warning("保存流式错误消息失败", exc_info=True)
            yield f"data: {json.dumps({'type': 'error', 'session_id': session_id, 'message': str(e)})}\n\n"

    return StreamingResponse(event_generator(), media_type="text/event-stream")


# ============ LLM 设置 ============

@app.get("/api/settings/llm", tags=["设置"])
async def get_llm_settings():
    """获取当前 LLM 配置和可选提供商列表"""
    cfg = get_effective_config()
    # 推断当前提供商
    current_provider = "custom"
    for key, p in AVAILABLE_PROVIDERS.items():
        if cfg["base_url"].rstrip("/") == p["base_url"].rstrip("/"):
            current_provider = key
            break
    return {
        "current": {
            "provider": current_provider,
            "base_url": cfg["base_url"],
            "model": cfg["model_name"],
            "has_key": bool(cfg["api_key"]) and cfg["api_key"] != "your_api_key_here",
        },
        "providers": AVAILABLE_PROVIDERS,
    }


@app.post("/api/settings/llm", tags=["设置"])
async def update_llm_settings(req: LLMSettingsRequest):
    """切换 LLM 提供商"""
    if req.provider == "custom":
        if not req.api_key or not req.base_url or not req.model_name:
            raise HTTPException(status_code=400, detail="自定义模式需要填写 api_key、base_url 和 model_name")
        configure_llm(api_key=req.api_key, base_url=req.base_url, model_name=req.model_name)
    elif req.provider in AVAILABLE_PROVIDERS:
        p = AVAILABLE_PROVIDERS[req.provider]
        # 使用 .env 中的 API Key 或系统默认
        from config import settings
        configure_llm(base_url=p["base_url"], model_name=p["default_model"])
    else:
        raise HTTPException(status_code=400, detail=f"未知提供商: {req.provider}")

    cfg = get_effective_config()
    return {
        "success": True,
        "message": f"已切换到 {AVAILABLE_PROVIDERS.get(req.provider, {}).get('name', req.provider)}",
        "config": {
            "base_url": cfg["base_url"],
            "model": cfg["model_name"],
        },
    }


# ============ 异常处理 ============
@app.exception_handler(HTTPException)
async def http_exception_handler(request, exc):
    return JSONResponse(
        status_code=exc.status_code,
        content={"success": False, "message": exc.detail, "timestamp": datetime.now().isoformat()},
    )


# ============ 启动 ============
if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8000, log_level="info")
