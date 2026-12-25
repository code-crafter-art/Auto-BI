"""
OmniData-Agent Router v3 — 精简版自动化数据科学工作台接口

重构要点：
- 从原 2145 行拆解为薄路由层（文件处理在 services/file_ingest.py，编排在 agents/runtime.py）
- 统一走 LangGraph 1.0+ 原生 Tool Calling + DuckDB + 安全沙箱 + SQLGlot 护栏
- 移除高频词误触发百度爬虫、移除运行时 pip install、移除手写正则 ReAct 双重循环
- 全异步 SSE 输出标准事件流，支持 HITL interrupt 暂停与 resume 恢复
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import time
import uuid
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import FileResponse, StreamingResponse
from langgraph.types import Command
from pydantic import BaseModel
from sqlalchemy.orm import Session

from agents.llm_setup import MockLLM, get_llm
from agents.runtime import get_unified_graph
from agents.state import new_turn_reset_fields
from chat_database import get_chat_db
from models.user import User
from routers.auth import get_user_from_token
from services.chat_history_service import (
    append_assistant_message_by_session_id,
    append_user_message,
    get_or_create_session,
    load_recent_history,
)
from services.code_sandbox import (
    clean_user_data,
    execute_code,
    get_user_generated_dir,
    get_user_upload_dir,
)
from services.file_ingest import (
    ALLOWED_EXTENSIONS,
    MAX_UPLOAD_BYTES,
    PDF_MAX_PAGES,
    UPLOAD_CHUNK_BYTES,
    build_file_preview,
    delete_file_cache,
    resolve_under,
    safe_upload_name,
)
from services.ocr_service import ocr_service
from services.tracing import trace_store

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/omni", tags=["OmniData"])


class ExecuteRequest(BaseModel):
    code: str
    timeout: Optional[int] = 60


class AnalyzeRequest(BaseModel):
    query: str
    files: List[str] = []
    mode: Optional[str] = "analysis"
    workspace_mode: Optional[str] = "auto"  # auto | warehouse | file | deep
    output_type: Optional[str] = "auto"
    allow_web_search: bool = False
    session_id: Optional[str] = None
    thread_id: Optional[str] = None
    resume: Optional[str] = None


class ExtractTablesRequest(BaseModel):
    filename: str
    max_pages: Optional[int] = 30
    use_ocr: Optional[bool] = None


def _sse(data: Dict[str, Any]) -> str:
    return f"data: {json.dumps(data, ensure_ascii=False, default=str)}\n\n"


def _step_label(node_name: str) -> tuple[str, str]:
    mapping = {
        "router_node": ("understand", "正在分析意图与路由策略..."),
        "clarify_node": ("understand", "等待用户补充澄清口径..."),
        "schema_node": ("understand", "正在读取语义层与数仓结构..."),
        "rag_schema_node": ("understand", "正在执行 Hybrid RAG 与动态 Schema Linking..."),
        "text2sql_node": ("execute", "正在生成结构化只读 SQL..."),
        "guardrail_execute_node": ("execute", "SQLGlot 安全校验并执行 DuckDB 查询..."),
        "deep_planner_node": ("understand", "正在拆解多维度归因子任务..."),
        "sql_worker_node": ("execute", "并行执行归因子查询..."),
        "file_agent_node": ("execute", "Tool Calling Agent 正在分析数据文件..."),
        "synthesizer_node": ("report", "正在生成结构化报告与 ECharts 图表..."),
        "chit_chat_node": ("report", "生成回复..."),
    }
    return mapping.get(node_name, ("execute", f"执行 {node_name}..."))


# ──────────── File Management ────────────

@router.post("/upload")
async def upload_file(
    file: UploadFile = File(...),
    current_user: User = Depends(get_user_from_token),
):
    ext = os.path.splitext(file.filename or "")[1].lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"不支持的文件格式 {ext}，支持: {', '.join(sorted(ALLOWED_EXTENSIONS))}",
        )

    upload_dir = get_user_upload_dir(current_user.id)
    filename = safe_upload_name(file.filename, ext)
    dest = resolve_under(upload_dir, filename)
    tmp_path = f"{dest}.{uuid.uuid4().hex[:8]}.uploading"
    total = 0
    try:
        with open(tmp_path, "wb") as out:
            while True:
                chunk = await file.read(UPLOAD_CHUNK_BYTES)
                if not chunk:
                    break
                total += len(chunk)
                if total > MAX_UPLOAD_BYTES:
                    raise HTTPException(status_code=413, detail="文件过大，超出服务器上限")
                out.write(chunk)
        os.replace(tmp_path, dest)
        delete_file_cache(upload_dir, filename)
    except HTTPException:
        if os.path.exists(tmp_path):
            os.remove(tmp_path)
        raise
    except Exception as exc:
        if os.path.exists(tmp_path):
            os.remove(tmp_path)
        raise HTTPException(status_code=500, detail=f"保存文件失败: {exc}")

    return {"filename": filename, "size": total, "message": "上传成功"}


@router.get("/files")
def list_files(current_user: User = Depends(get_user_from_token)):
    upload_dir = get_user_upload_dir(current_user.id)
    items = []
    for name in sorted(os.listdir(upload_dir)):
        if name.startswith("."):
            continue
        p = os.path.join(upload_dir, name)
        if os.path.isfile(p):
            items.append({
                "filename": name,
                "size": os.path.getsize(p),
                "ext": os.path.splitext(name)[1].lower(),
            })
    return {"files": items}


@router.delete("/files/{filename:path}")
def delete_file(filename: str, current_user: User = Depends(get_user_from_token)):
    upload_dir = get_user_upload_dir(current_user.id)
    path = resolve_under(upload_dir, filename)
    if not os.path.exists(path):
        raise HTTPException(status_code=404, detail="文件不存在")
    os.remove(path)
    delete_file_cache(upload_dir, filename)
    return {"message": f"已删除 {filename}"}


@router.get("/download/{filename:path}")
def download_uploaded(filename: str, current_user: User = Depends(get_user_from_token)):
    upload_dir = get_user_upload_dir(current_user.id)
    path = resolve_under(upload_dir, filename)
    if not os.path.exists(path):
        raise HTTPException(status_code=404, detail="文件不存在")
    return FileResponse(path, filename=os.path.basename(path))


@router.get("/preview/{filename:path}")
def preview_file(filename: str, current_user: User = Depends(get_user_from_token)):
    upload_dir = get_user_upload_dir(current_user.id)
    gen_dir = get_user_generated_dir(current_user.id)
    up_path = resolve_under(upload_dir, filename)
    if os.path.exists(up_path):
        data = build_file_preview(upload_dir, filename)
        data["source"] = "upload"
        return data
    gen_path = resolve_under(gen_dir, filename)
    if os.path.exists(gen_path):
        data = build_file_preview(gen_dir, filename)
        data["source"] = "generated"
        return data
    raise HTTPException(status_code=404, detail="文件不存在")


@router.post("/execute")
async def manual_execute(req: ExecuteRequest, current_user: User = Depends(get_user_from_token)):
    if not req.code or not req.code.strip():
        raise HTTPException(status_code=400, detail="代码不能为空")
    return await asyncio.to_thread(execute_code, req.code, current_user.id, req.timeout or 60)


# ──────────── Unified Agent SSE Stream ────────────

async def run_unified_sse(
    req: AnalyzeRequest,
    *,
    user_id: int,
    session_id: Optional[str],
    history: List[Dict[str, Any]],
):
    t_start = time.perf_counter()
    upload_dir = get_user_upload_dir(user_id)
    gen_dir = get_user_generated_dir(user_id)
    thread_id = req.thread_id or session_id or f"th_{uuid.uuid4().hex[:12]}"
    config = {"configurable": {"thread_id": thread_id}, "recursion_limit": 25}

    selected_files = []
    for fn in req.files or []:
        try:
            p = resolve_under(upload_dir, fn)
            if os.path.isfile(p):
                selected_files.append(fn)
        except HTTPException:
            continue

    trace_run = trace_store.start_trace(
        query=req.query if not req.resume else f"[RESUME] {req.resume}",
        mode=req.workspace_mode or ("file" if selected_files else "warehouse"),
        session_id=session_id,
        user_id=user_id,
    )

    yield _sse({
        "type": "status",
        "event": "RUN_STARTED",
        "stage": "understand",
        "message": "已接入 Auto-BI v3 LangGraph 运行时...",
        "session_id": session_id,
        "thread_id": thread_id,
    })

    graph = await get_unified_graph()
    graph_input: Any
    if req.resume is not None:
        # 写入用户澄清答案后，从 interrupt_before=['clarify_node'] 断点恢复
        await graph.aupdate_state(config, {"clarification_answer": req.resume})
        graph_input = None
    else:
        graph_input = {
            **new_turn_reset_fields(),
            "query": req.query,
            "original_query": req.query,
            "workspace_mode": (req.workspace_mode or "auto").lower(),
            "task_mode": (req.mode or "analysis").lower(),
            "output_type": (req.output_type or "auto").lower(),
            "allow_web_search": bool(req.allow_web_search),
            "skip_report_llm": True,
            "chart_preferences": "auto",
            "history": history,
            "user_id": user_id,
            "session_id": session_id,
            "selected_files": selected_files,
            "upload_dir": upload_dir,
            "generated_dir": gen_dir,
        }

    accumulated_state: Dict[str, Any] = {}
    all_traces: List[Dict[str, Any]] = []
    total_tokens = 0
    interrupted_payload = None

    try:
        async for chunk in graph.astream(graph_input, config=config, stream_mode="updates"):
            if "__interrupt__" in chunk:
                raw_intr = chunk["__interrupt__"]
                if raw_intr:
                    val = getattr(raw_intr[0], "value", raw_intr[0])
                    interrupted_payload = val if isinstance(val, dict) else {"question": str(val), "options": []}
                continue

            for node_name, node_out in chunk.items():
                if not isinstance(node_out, dict):
                    continue
                stage, msg = _step_label(node_name)
                yield _sse({
                    "type": "status",
                    "event": "STEP_FINISHED",
                    "stage": stage,
                    "node": node_name,
                    "message": msg,
                    "session_id": session_id,
                    "thread_id": thread_id,
                })

                # 合并可累加字段
                for k, v in node_out.items():
                    if k == "trace_events" and isinstance(v, list):
                        all_traces.extend(v)
                        for tr in v:
                            if tr.get("thought"):
                                yield _sse({"type": "react_thought", "thought": tr["thought"]})
                            trace_run.add_span(
                                tr.get("step", node_name),
                                kind="node",
                                status=tr.get("status", "ok"),
                                duration_ms=int(tr.get("duration_ms") or 0),
                                tokens=int(tr.get("tokens") or 0),
                                metadata={"role": tr.get("role"), "action": tr.get("action")},
                            )
                    elif k == "total_tokens":
                        total_tokens += int(v or 0)
                    elif k == "sub_results" and isinstance(v, list):
                        accumulated_state.setdefault("sub_results", []).extend(v)
                    else:
                        accumulated_state[k] = v

        # Check HITL pause (interrupt_before=['clarify_node'])
        if interrupted_payload is None:
            snap = await graph.aget_state(config)
            if snap and snap.next and "clarify_node" in snap.next:
                vals = snap.values or {}
                interrupted_payload = {
                    "kind": "clarification",
                    "question": vals.get("clarification_question") or "您的分析需求还比较宽泛，请选择想优先查看的方向：",
                    "options": vals.get("clarification_options") or [
                        "月度销售额与订单量趋势",
                        "各州订单量与客单价排名",
                        "热销产品分类营收 Top 10",
                        "准时送达率与评价评分关联",
                    ],
                    "original_query": vals.get("original_query") or vals.get("query") or req.query,
                }

        if interrupted_payload is not None:
            trace_run.intent = accumulated_state.get("intent") or "clarify"
            trace_run.finish(status="interrupted")
            trace_store.save_trace(trace_run)
            yield _sse({
                "type": "interrupt",
                "event": "INTERRUPT",
                "thread_id": thread_id,
                "session_id": session_id,
                "payload": interrupted_payload,
            })
            yield _sse({"type": "done", "session_id": session_id, "thread_id": thread_id, "interrupted": True})
            return

        elapsed = round(time.perf_counter() - t_start, 2)
        insights = accumulated_state.get("insights") or "分析完成。"
        charts = accumulated_state.get("charts") or []
        plots = accumulated_state.get("plots") or []
        gen_files = accumulated_state.get("generated_files") or []
        sql_query = accumulated_state.get("sql_query")
        sql_error = accumulated_state.get("sql_error")
        sql_columns = accumulated_state.get("sql_columns") or []
        sql_rows = accumulated_state.get("sql_result") or []
        exec_ok = not bool(sql_error and not sql_rows and not plots and not accumulated_state.get("sub_results"))

        # 推送执行细节与产物
        yield _sse({
            "type": "stage",
            "stage": "execute",
            "success": exec_ok,
            "executable_code": accumulated_state.get("executed_code") or "",
            "stdout": accumulated_state.get("stdout") or "",
            "stderr": accumulated_state.get("stderr") or (sql_error or ""),
            "plots": plots,
            "generated_files": gen_files,
            "sandbox_mode": accumulated_state.get("sandbox_mode"),
            "sql_query": sql_query,
            "sql_columns": sql_columns,
            "sql_rows": sql_rows[:100],
            "sql_row_count": accumulated_state.get("sql_row_count", len(sql_rows)),
            "engine_used": accumulated_state.get("engine_used"),
            "guardrail_blocked": bool(accumulated_state.get("guardrail_blocked")),
            "rag_hits": accumulated_state.get("rag_hits") or [],
            "charts": charts,
            "follow_up_questions": accumulated_state.get("follow_up_questions") or [],
            "sub_results": accumulated_state.get("sub_results") or [],
            "total_tokens": total_tokens,
        })

        yield _sse({"type": "react_trace", "trace": all_traces})

        # 真流式 Token 输出：若 synthesizer 提供了 stream_prompt_* 且非 MockLLM，则直接逐 token 流式吐出报告
        stream_sys = accumulated_state.get("stream_prompt_system")
        stream_usr = accumulated_state.get("stream_prompt_user")
        if stream_sys and stream_usr:
            from langchain_core.messages import HumanMessage, SystemMessage
            llm = get_llm(temperature=0.15)
            if not isinstance(llm, MockLLM):
                streamed_parts: List[str] = []
                stream_tokens = 0
                try:
                    async for msg_chunk in llm.astream([SystemMessage(content=stream_sys), HumanMessage(content=stream_usr)]):
                        um = getattr(msg_chunk, "usage_metadata", None) or {}
                        if isinstance(um, dict) and um.get("total_tokens"):
                            stream_tokens = int(um["total_tokens"])
                        piece = msg_chunk.content if hasattr(msg_chunk, "content") else ""
                        if isinstance(piece, str) and piece:
                            streamed_parts.append(piece)
                            yield _sse({"type": "token", "text": piece, "session_id": session_id})
                    if streamed_parts:
                        insights = "".join(streamed_parts).strip()
                    total_tokens += stream_tokens
                except Exception as st_exc:
                    logger.warning(f"流式报告生成降级: {st_exc}")
                    yield _sse({"type": "token", "text": insights, "session_id": session_id})
            else:
                yield _sse({"type": "token", "text": insights, "session_id": session_id})
        else:
            yield _sse({"type": "token", "text": insights, "session_id": session_id})

        if session_id:
            try:
                append_assistant_message_by_session_id(
                    user_id,
                    session_id,
                    {
                        "success": exec_ok,
                        "insights": insights,
                        "charts": charts,
                        "data": {
                            "intent": accumulated_state.get("intent"),
                            "sql_query": sql_query,
                            "sql_error": sql_error,
                        },
                    },
                    is_error=not exec_ok,
                )
            except Exception:
                logger.warning("保存 OmniData 历史失败", exc_info=True)

        trace_run.intent = accumulated_state.get("intent")
        trace_run.sandbox_mode = accumulated_state.get("sandbox_mode")
        trace_run.guardrail_blocked = bool(accumulated_state.get("guardrail_blocked"))
        trace_run.rag_hits = len(accumulated_state.get("rag_hits") or [])
        trace_run.finish(status="ok" if exec_ok else "error", error=sql_error if not exec_ok else None)
        trace_store.save_trace(trace_run)

        yield _sse({
            "type": "stage",
            "stage": "report",
            "generated_files": gen_files,
            "session_id": session_id,
        })
        yield _sse({
            "type": "done",
            "event": "RUN_FINISHED",
            "session_id": session_id,
            "thread_id": thread_id,
            "execution_time": elapsed,
            "total_tokens": total_tokens,
            "trace_id": trace_run.trace_id,
        })

    except Exception as exc:
        logger.error(f"Unified stream error: {exc}", exc_info=True)
        raw_err = str(exc)
        low = raw_err.lower()
        if "401" in raw_err or "token is invalid" in low or "invalid api key" in low or "authentication" in low:
            user_msg = "模型 API Key 无效或已过期，请在服务端 backend/.env 中配置有效密钥后重试。"
        else:
            user_msg = raw_err
        trace_run.finish(status="error", error=raw_err)
        trace_store.save_trace(trace_run)
        yield _sse({"type": "error", "event": "RUN_ERROR", "message": user_msg, "session_id": session_id})


@router.post("/analyze/stream")
async def analyze_stream(
    req: AnalyzeRequest,
    current_user: User = Depends(get_user_from_token),
    chat_db: Session = Depends(get_chat_db),
):
    if req.resume is None and (not req.query or not req.query.strip()):
        raise HTTPException(status_code=400, detail="分析需求不能为空")

    session = get_or_create_session(chat_db, current_user.id, req.session_id, req.query or req.resume or "分析")
    history = load_recent_history(chat_db, current_user.id, session.id, limit=6)
    if req.resume is None:
        append_user_message(chat_db, session, req.query)
    else:
        append_user_message(chat_db, session, f"[补充确认] {req.resume}")

    return StreamingResponse(
        run_unified_sse(req, user_id=current_user.id, session_id=session.id, history=history),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


# ──────────── Generated Files & PDF OCR ────────────

@router.get("/generated")
def list_generated(current_user: User = Depends(get_user_from_token)):
    gen_dir = get_user_generated_dir(current_user.id)
    files = []
    for f in sorted(os.listdir(gen_dir)):
        fpath = os.path.join(gen_dir, f)
        if os.path.isfile(fpath) and not f.startswith("omni_"):
            files.append({"filename": f, "size": os.path.getsize(fpath)})
    return {"files": files}


@router.get("/generated/{filename:path}")
def download_generated(filename: str, current_user: User = Depends(get_user_from_token)):
    gen_dir = get_user_generated_dir(current_user.id)
    safe_path = resolve_under(gen_dir, filename)
    if not os.path.exists(safe_path):
        raise HTTPException(status_code=404, detail="文件不存在")
    return FileResponse(safe_path, filename=os.path.basename(safe_path))


@router.post("/extract-tables")
async def extract_pdf_tables(req: ExtractTablesRequest, current_user: User = Depends(get_user_from_token)):
    upload_dir = get_user_upload_dir(current_user.id)
    path = resolve_under(upload_dir, req.filename)
    if not os.path.exists(path):
        raise HTTPException(status_code=404, detail="文件不存在")
    if os.path.splitext(req.filename)[1].lower() != ".pdf":
        raise HTTPException(status_code=400, detail="仅支持 PDF 文件")
    max_pages = max(1, min(req.max_pages or 30, PDF_MAX_PAGES))
    res = await asyncio.to_thread(ocr_service.extract_tables_from_pdf, path, max_pages)
    return {"success": True, "filename": req.filename, **res}


@router.post("/cleanup")
def cleanup_user_data(current_user: User = Depends(get_user_from_token)):
    clean_user_data(current_user.id)
    return {"message": "用户数据已清理"}
