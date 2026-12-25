"""
OmniData-Agent Router — 自动化数据科学工作台（每用户数据隔离）

Endpoints:
  POST   /api/omni/upload            — 上传文件（当前用户）
  GET    /api/omni/files             — 列出当前用户已上传文件
  DELETE /api/omni/files/:name       — 删除当前用户文件
  GET    /api/omni/preview/:file     — 预览文件内容
  POST   /api/omni/execute           — 直接执行 Python 代码
  POST   /api/omni/analyze/stream    — Agent 端到端分析（SSE 流）
  GET    /api/omni/generated         — 列出当前用户生成的文件
  GET    /api/omni/generated/:file   — 下载当前用户生成的文件
  POST   /api/omni/cleanup           — 主动清理当前用户数据
"""
import os
import ast
import json
import math
import uuid
import logging
import re
import time
import hashlib
import asyncio
from datetime import date, datetime
from decimal import Decimal
from typing import Optional
from fastapi import APIRouter, HTTPException, UploadFile, File, Depends
from fastapi.responses import StreamingResponse, FileResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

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
    execute_code,
    get_user_upload_dir,
    get_user_generated_dir,
    clean_user_data,
)
from services.package_installer import detect_missing_module, install_missing_module, requirement_for_module
from services.ocr_service import ocr_service
from services.web_file_searcher import get_web_file_searcher
from agents.llm_setup import get_llm
from services.rag_service import rag_service
from agents.multi_agent import MultiAgentWorkflow, MultiAgentWorkflowLite
from agents.workspace_react import WorkspaceReActAgent
from agents.multi_agent_react import MultiAgentReAct

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/omni", tags=["OmniData"])

# ──────────── Schemas ────────────

class ExecuteRequest(BaseModel):
    code: str
    timeout: Optional[int] = 60

class AnalyzeRequest(BaseModel):
    query: str
    files: list[str] = []
    mode: Optional[str] = "analysis"
    output_type: Optional[str] = "auto"
    session_id: Optional[str] = None

# ──────────── File Management ────────────

ALLOWED_EXTENSIONS = {".csv", ".xlsx", ".xls", ".sqlite", ".db", ".json", ".pdf"}
SAFE_FILENAME_RE = re.compile(r"[^\w.()\-一-鿿 ]+", re.UNICODE)
CACHE_DIRNAME = ".omni_cache"
CACHE_VERSION = "v3"
MAX_UPLOAD_BYTES = int(os.getenv("OMNI_MAX_UPLOAD_BYTES", str(200 * 1024 * 1024)))
UPLOAD_CHUNK_BYTES = int(os.getenv("OMNI_UPLOAD_CHUNK_BYTES", str(1024 * 1024)))
FILE_CONTEXT_CHAR_LIMIT = int(os.getenv("OMNI_FILE_CONTEXT_CHARS", "6000"))
FILE_BLOCK_CHAR_LIMIT = int(os.getenv("OMNI_FILE_BLOCK_CHARS", "18000"))
PDF_MAX_PAGES = min(30, int(os.getenv("OMNI_PDF_MAX_PAGES", "30")))
PDF_MAX_CHARS = int(os.getenv("OMNI_PDF_MAX_CHARS", "20000"))
PDF_PREVIEW_CHARS = int(os.getenv("OMNI_PDF_PREVIEW_CHARS", "8000"))
MAX_CODE_REPAIR_ATTEMPTS = max(1, min(4, int(os.getenv("OMNI_MAX_CODE_REPAIRS", "3"))))


def _resolve_under(base_dir: str, filename: str) -> str:
    """Resolve a user-supplied filename under base_dir and reject traversal."""
    base = os.path.abspath(base_dir)
    path = os.path.abspath(os.path.normpath(os.path.join(base, filename)))
    if os.path.commonpath([base, path]) != base:
        raise HTTPException(status_code=400, detail="非法路径")
    return path


def _safe_upload_name(filename: str | None, fallback_ext: str) -> str:
    """Normalize browser-provided upload filenames before writing to disk."""
    basename = os.path.basename(filename or "")
    stem, ext = os.path.splitext(basename)
    ext = (ext or fallback_ext).lower()
    stem = SAFE_FILENAME_RE.sub("_", stem).strip(" ._")[:80] or "data"
    return f"{stem}{ext}"


def _json_safe_value(value):
    if value is None:
        return None
    if isinstance(value, float) and (math.isnan(value) or math.isinf(value)):
        return None
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return float(value)
    try:
        import numpy as np
        import pandas as pd
        if pd.isna(value):
            return None
        if isinstance(value, np.generic):
            return value.item()
    except Exception:
        pass
    return value


def _rows_to_json_safe(rows: list[dict]) -> list[dict]:
    return [{k: _json_safe_value(v) for k, v in row.items()} for row in rows]


def _truncate_text(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text
    return text[:limit] + f"\n...（上下文过长，已截断到 {limit} 字符）"


def _cache_dir(upload_dir: str) -> str:
    path = os.path.join(upload_dir, CACHE_DIRNAME)
    os.makedirs(path, exist_ok=True)
    return path


def _cache_path(upload_dir: str, filename: str) -> str:
    digest = hashlib.sha256(filename.encode("utf-8")).hexdigest()
    return os.path.join(_cache_dir(upload_dir), f"{digest}.json")


def _file_cache_meta(path: str, filename: str) -> dict:
    stat = os.stat(path)
    return {
        "version": CACHE_VERSION,
        "filename": filename,
        "size": stat.st_size,
        "mtime_ns": stat.st_mtime_ns,
    }


def _load_file_cache(upload_dir: str, filename: str) -> Optional[dict]:
    fpath = _resolve_under(upload_dir, filename)
    cache_path = _cache_path(upload_dir, filename)
    if not os.path.exists(fpath) or not os.path.exists(cache_path):
        return None
    try:
        with open(cache_path, "r", encoding="utf-8") as f:
            cache = json.load(f)
        if cache.get("meta") != _file_cache_meta(fpath, filename):
            return None
        return cache
    except Exception:
        return None


def _write_file_cache(upload_dir: str, filename: str, cache: dict) -> None:
    cache_path = _cache_path(upload_dir, filename)
    tmp_path = f"{cache_path}.{uuid.uuid4().hex[:8]}.tmp"
    try:
        with open(tmp_path, "w", encoding="utf-8") as f:
            json.dump(cache, f, ensure_ascii=False)
        os.replace(tmp_path, cache_path)
    except Exception as exc:
        logger.debug(f"OmniData cache write skipped for {filename}: {exc}")
        try:
            if os.path.exists(tmp_path):
                os.remove(tmp_path)
        except OSError:
            pass


def _delete_file_cache(upload_dir: str, filename: str) -> None:
    try:
        cache_path = _cache_path(upload_dir, filename)
        if os.path.exists(cache_path):
            os.remove(cache_path)
    except OSError:
        pass


def _read_json_dataframe(path: str, nrows: int = 200):
    import pandas as pd
    try:
        reader = pd.read_json(path, lines=True, chunksize=nrows)
        return next(reader).head(nrows)
    except (ValueError, StopIteration, TypeError):
        return pd.read_json(path).head(nrows)


def _preview_dataframe(df, row_limit: int = 200):
    rows = _rows_to_json_safe(df.to_dict(orient="records"))
    return {
        "columns": [str(col) for col in df.columns],
        "rows": rows,
        "shape": list(df.shape),
        "dtypes": {str(col): str(dtype) for col, dtype in df.dtypes.items()},
        "message": f"前 {len(df)} 行" if len(df) < row_limit else f"前 {row_limit} 行（完整数据请下载）",
    }


def _preview_xlsx_readonly(path: str, row_limit: int = 200) -> dict:
    """Read a small XLSX preview with openpyxl read-only mode instead of full pandas parsing."""
    from openpyxl import load_workbook

    workbook = load_workbook(path, read_only=True, data_only=True)
    try:
        sheet = workbook.active
        rows_iter = sheet.iter_rows(max_row=row_limit + 1, values_only=True)
        header = next(rows_iter, None)
        if header is None:
            return {"columns": [], "rows": [], "shape": [0, 0], "dtypes": {}, "message": "空工作表"}

        columns = [str(value).strip() if value not in (None, "") else f"column_{idx + 1}" for idx, value in enumerate(header)]
        records = []
        type_sets = {col: set() for col in columns}
        for values in rows_iter:
            record = {}
            for idx, col in enumerate(columns):
                value = values[idx] if idx < len(values) else None
                safe_value = _json_safe_value(value)
                record[col] = safe_value
                if safe_value is not None:
                    type_sets[col].add(type(safe_value).__name__)
            records.append(record)

        dtypes = {col: (next(iter(types)) if len(types) == 1 else "mixed") for col, types in type_sets.items()}
        return {
            "columns": columns,
            "rows": records,
            "shape": [len(records), len(columns)],
            "dtypes": dtypes,
            "message": f"工作表 {sheet.title} 前 {len(records)} 行" if len(records) < row_limit else f"工作表 {sheet.title} 前 {row_limit} 行（完整数据请下载）",
        }
    finally:
        workbook.close()


def _context_from_preview(filename: str, type_label: str, preview: dict) -> str:
    columns = preview.get("columns") or []
    rows = (preview.get("rows") or [])[:5]
    sample = json.dumps(rows, ensure_ascii=False, default=str)
    shape = preview.get("shape")
    message = preview.get("message")
    parts = [
        f"文件: {filename}",
        f"类型: {type_label}",
        f"列: {columns}",
    ]
    if shape:
        parts.append(f"预览形状: {shape}")
    if message:
        parts.append(f"说明: {message}")
    parts.append(f"前{len(rows)}行样本(JSON):\n{sample}")
    return _truncate_text("\n".join(parts), FILE_CONTEXT_CHAR_LIMIT)


def _clean_pdf_metadata(metadata) -> dict:
    result = {}
    if not metadata:
        return result
    for key, value in dict(metadata).items():
        clean_key = str(key).lstrip("/")
        if value is None:
            continue
        result[clean_key] = _json_safe_value(str(value))
    return result


def _normalize_pdf_text(text: str) -> str:
    text = (text or "").replace("\x00", "")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _extract_pdf_with_pymupdf(path: str, max_pages: int, max_chars: int) -> dict:
    import fitz

    doc = fitz.open(path)
    try:
        if doc.needs_pass:
            if not doc.authenticate(""):
                raise ValueError("PDF 已加密，无法读取文本")

        page_count = doc.page_count
        pages_to_read = min(max_pages, page_count)
        page_texts = []
        total_chars = 0
        truncated = page_count > max_pages
        pages_read = 0

        for page_index in range(pages_to_read):
            pages_read += 1
            page = doc.load_page(page_index)
            page_text = _normalize_pdf_text(page.get_text("text", sort=True))
            if not page_text:
                continue
            remaining = max_chars - total_chars
            if remaining <= 0:
                truncated = True
                break
            if len(page_text) > remaining:
                page_text = page_text[:remaining]
                truncated = True
            total_chars += len(page_text)
            page_texts.append(page_text)

        return {
            "text": "\n\n".join(page_texts),
            "page_count": page_count,
            "pages_read": pages_read,
            "metadata": doc.metadata or {},
            "truncated": truncated,
            "engine": "PyMuPDF",
        }
    finally:
        doc.close()


def _extract_pdf_with_pypdf(path: str, max_pages: int, max_chars: int) -> dict:
    from pypdf import PdfReader

    reader = PdfReader(path, strict=False)
    if reader.is_encrypted:
        try:
            reader.decrypt("")
        except Exception as exc:
            raise ValueError("PDF 已加密，无法读取文本") from exc
        if reader.is_encrypted:
            raise ValueError("PDF 已加密，无法读取文本")

    page_count = len(reader.pages)
    page_texts = []
    total_chars = 0
    pages_read = 0
    truncated = page_count > max_pages

    for page in reader.pages[:max_pages]:
        pages_read += 1
        try:
            page_text = _normalize_pdf_text(page.extract_text() or "")
        except Exception:
            page_text = ""
        if not page_text:
            continue
        remaining = max_chars - total_chars
        if remaining <= 0:
            truncated = True
            break
        if len(page_text) > remaining:
            page_text = page_text[:remaining]
            truncated = True
        total_chars += len(page_text)
        page_texts.append(page_text)

    return {
        "text": "\n\n".join(page_texts),
        "page_count": page_count,
        "pages_read": pages_read,
        "metadata": _clean_pdf_metadata(reader.metadata),
        "truncated": truncated,
        "engine": "pypdf",
    }


def _extract_pdf_preview(path: str, filename: str) -> dict:
    max_pages = max(1, min(30, PDF_MAX_PAGES))
    max_chars = max(1000, PDF_MAX_CHARS)
    tables = []
    used_ocr = False

    try:
        extracted = _extract_pdf_with_pymupdf(path, max_pages, max_chars)
    except ImportError:
        extracted = _extract_pdf_with_pypdf(path, max_pages, max_chars)

    text = extracted.get("text") or ""
    page_count = int(extracted.get("page_count") or 0)
    pages_read = int(extracted.get("pages_read") or 0)
    truncated = bool(extracted.get("truncated"))

    # 如果文本提取为空，尝试使用 OCR
    if not text.strip() and ocr_service.available:
        logger.info(f"  [OCR] {filename} 文本提取为空，尝试使用 DeepSeek-OCR...")
        try:
            ocr_result = ocr_service.extract_pdf_with_ocr(path, max_pages)
            text = ocr_result.get("text") or ""
            page_count = ocr_result.get("page_count", page_count)
            pages_read = ocr_result.get("pages_read", pages_read)
            truncated = ocr_result.get("truncated", truncated)
            used_ocr = True

            # 从 OCR 结果中提取表格
            for page in ocr_result.get("pages", []):
                page_tables = page.get("tables", [])
                for idx, table in enumerate(page_tables):
                    if table:
                        tables.append({
                            "page": page["page_num"],
                            "table_index": idx,
                            "headers": table[0] if table else [],
                            "data": table[1:] if len(table) > 1 else [],
                        })
        except Exception as e:
            logger.warning(f"  [OCR] {filename} OCR 处理失败: {e}")

    # 如果有文本但没有表格，尝试提取表格（文本型 PDF）
    if text.strip() and not tables:
        try:
            import fitz
            doc = fitz.open(path)
            for page_index in range(min(max_pages, len(doc))):
                page = doc.load_page(page_index)
                try:
                    page_tables = page.find_tables()
                    if page_tables and page_tables.tables:
                        for tbl_idx, tbl in enumerate(page_tables.tables):
                            try:
                                df = tbl.to_pandas()
                                tables.append({
                                    "page": page_index + 1,
                                    "table_index": tbl_idx,
                                    "headers": df.columns.tolist(),
                                    "data": df.values.tolist(),
                                })
                            except Exception:
                                pass
                except Exception:
                    pass
            doc.close()
        except Exception:
            pass

    # 生成消息
    if not text.strip():
        if used_ocr:
            message = "OCR 处理后仍未提取到有效文本，请检查 PDF 质量。"
        else:
            message = "未提取到文本；该 PDF 可能是扫描件或图片型文档。如需 OCR 支持，请配置 LLM_API_KEY。"
    else:
        message_parts = [f"PDF 共 {page_count} 页，预览仅读取前 {pages_read} 页、提取 {len(text)} 字符"]
        if used_ocr:
            message_parts.append("（已使用 OCR）")
        if tables:
            message_parts.append(f"，检测到 {len(tables)} 个表格")
        if page_count > max_pages:
            message_parts.append("（PDF 预览最多读取前 30 页）")
        elif truncated:
            message_parts.append("（已截断）")
        message = "".join(message_parts)

    return {
        "kind": "pdf",
        "columns": [],
        "rows": [],
        "shape": None,
        "dtypes": {},
        "text": _truncate_text(text, PDF_PREVIEW_CHARS),
        "pageCount": page_count,
        "pagesRead": pages_read,
        "metadata": _clean_pdf_metadata(extracted.get("metadata")),
        "truncated": truncated or len(text) > PDF_PREVIEW_CHARS,
        "message": message,
        "tables": tables,
        "usedOcr": used_ocr,
    }


def _context_from_pdf_preview(filename: str, preview: dict) -> str:
    metadata = preview.get("metadata") or {}
    tables = preview.get("tables") or []
    parts = [
        f"文件: {filename}",
        "类型: PDF 文档",
        f"页数: {preview.get('pageCount', 0)}，已读取页数: {preview.get('pagesRead', 0)}",
    ]
    if metadata:
        parts.append(f"元数据: {json.dumps(metadata, ensure_ascii=False, default=str)[:800]}")
    if preview.get("message"):
        parts.append(f"说明: {preview['message']}")
    if preview.get("usedOcr"):
        parts.append("处理方式: 使用 DeepSeek-OCR 进行光学字符识别")

    # 添加表格信息
    if tables:
        parts.append(f"\n检测到 {len(tables)} 个表格:")
        for idx, tbl in enumerate(tables[:5]):  # 最多显示前 5 个表格的摘要
            headers = tbl.get("headers", [])
            data = tbl.get("data", [])
            parts.append(f"\n表格 {idx + 1} (第 {tbl.get('page', '?')} 页):")
            parts.append(f"  列名: {headers}")
            parts.append(f"  行数: {len(data)}")
            if data:
                parts.append(f"  前 2 行数据示例:")
                for row in data[:2]:
                    parts.append(f"    {row}")
        if len(tables) > 5:
            parts.append(f"\n（还有 {len(tables) - 5} 个表格未显示...）")

    text = preview.get("text") or ""
    if text.strip():
        parts.append("\n文本片段:\n" + text)
    else:
        parts.append("\n（未提取到可用文本）")

    return _truncate_text("\n".join(parts), FILE_CONTEXT_CHAR_LIMIT)


def _build_file_cache(upload_dir: str, filename: str) -> dict:
    fpath = _resolve_under(upload_dir, filename)
    ext = os.path.splitext(filename)[1].lower()
    meta = _file_cache_meta(fpath, filename)
    cache = {"meta": meta, "created_at": time.time(), "preview": None, "context": ""}
    row_limit = 200

    try:
        import pandas as pd

        if ext == ".csv":
            df = pd.read_csv(fpath, nrows=row_limit)
            preview = _preview_dataframe(df, row_limit=row_limit)
            type_label = "CSV"
        elif ext == ".xlsx":
            preview = _preview_xlsx_readonly(fpath, row_limit=row_limit)
            type_label = "Excel"
        elif ext == ".xls":
            df = pd.read_excel(fpath, nrows=row_limit)
            preview = _preview_dataframe(df, row_limit=row_limit)
            type_label = "Excel"
        elif ext == ".json":
            df = _read_json_dataframe(fpath, nrows=row_limit)
            preview = _preview_dataframe(df, row_limit=row_limit)
            type_label = "JSON"
        elif ext in (".sqlite", ".db"):
            import sqlite3
            conn = sqlite3.connect(fpath)
            try:
                tables = pd.read_sql("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name", conn)
                if tables.empty:
                    preview = {"columns": [], "rows": [], "shape": [0, 0], "dtypes": {}, "message": "数据库中没有表"}
                    type_label = "SQLite"
                else:
                    first_table = tables.iloc[0]["name"]
                    df = pd.read_sql(f'SELECT * FROM "{first_table}" LIMIT {row_limit}', conn)
                    preview = _preview_dataframe(df, row_limit=row_limit)
                    preview["message"] = f"表 {first_table} 前 {len(df)} 行；表列表：{tables['name'].tolist()}"
                    type_label = f"SQLite（首表 {first_table}）"
            finally:
                conn.close()
        elif ext == ".pdf":
            preview = _extract_pdf_preview(fpath, filename)
            type_label = "PDF"
        else:
            preview = {"columns": [], "rows": [], "shape": None, "dtypes": {}, "message": f"不支持预览 {ext} 文件，可直接下载"}
            type_label = ext or "未知"

        cache["preview"] = preview
        cache["context"] = _context_from_pdf_preview(filename, preview) if ext == ".pdf" else _context_from_preview(filename, type_label, preview)
    except Exception as exc:
        error = str(exc)
        cache["error"] = error
        cache["preview"] = {"columns": [], "rows": [], "shape": None, "dtypes": {}, "message": f"预览失败: {error}"}
        cache["context"] = f"文件: {filename}（读取失败: {error}）"

    return cache


def _get_file_cache(upload_dir: str, filename: str) -> dict:
    cache = _load_file_cache(upload_dir, filename)
    if cache:
        return cache
    cache = _build_file_cache(upload_dir, filename)
    _write_file_cache(upload_dir, filename, cache)
    return cache


def _describe_file_context(upload_dir: str, filename: str) -> str:
    """Build a compact schema/sample/text block for supported files."""
    fpath = _resolve_under(upload_dir, filename)
    if not os.path.exists(fpath):
        return f"文件: {filename}（不存在或已过期）"
    if os.path.splitext(filename)[1].lower() in ALLOWED_EXTENSIONS:
        return _get_file_cache(upload_dir, filename).get("context") or f"文件: {filename}（没有可用上下文）"
    return f"文件: {filename}（暂不支持读取上下文）"


def _schema_instruction(upload_dir: str, filename: str) -> str:
    fpath = _resolve_under(upload_dir, filename)
    if not os.path.exists(fpath):
        return f"- '{filename}' → 文件不存在或已过期"
    ext = os.path.splitext(filename)[1].lower()
    if ext in (".csv", ".xlsx", ".xls", ".json"):
        return f"- '{filename}' → 推荐读取: df = load_data('{filename}')"
    if ext in (".sqlite", ".db"):
        return f"- '{filename}' → 推荐读取: tables = list_sqlite_tables('{filename}'); df = load_data('{filename}', table=tables[0])"
    if ext == ".pdf":
        return f"- '{filename}' → 推荐读取: doc = load_pdf('{filename}'); text = doc['text']"
    return f"- '{filename}' → 不支持的扩展名 {ext}"


def _extract_python_code(text: str) -> str:
    code_blocks = re.findall(r"<python_code_block>\n?(.*?)</python_code_block>", text, re.DOTALL)
    if code_blocks:
        return code_blocks[0].strip()
    fenced = re.findall(r"```(?:python|py)?\n(.*?)```", text, re.DOTALL | re.IGNORECASE)
    if fenced:
        return fenced[-1].strip()
    return ""


@router.post("/upload")
async def upload_file(
    file: UploadFile = File(...),
    current_user: User = Depends(get_user_from_token),
):
    """上传文件到当前用户的工作区"""
    original_name = file.filename or "data.csv"
    ext = os.path.splitext(os.path.basename(original_name))[1].lower() or ".csv"
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(status_code=400, detail=f"不支持的文件格式: {ext}，支持 {sorted(ALLOWED_EXTENSIONS)}")

    save_name = _safe_upload_name(original_name, ext)
    upload_dir = get_user_upload_dir(current_user.id)
    save_path = _resolve_under(upload_dir, save_name)
    if os.path.exists(save_path):
        name_stem = os.path.splitext(save_name)[0]
        save_name = f"{name_stem}_{uuid.uuid4().hex[:4]}{ext}"
        save_path = _resolve_under(upload_dir, save_name)

    started = time.perf_counter()
    total_size = 0
    tmp_name = f".{save_name}.{uuid.uuid4().hex[:8]}.uploading"
    tmp_path = _resolve_under(upload_dir, tmp_name)

    try:
        with open(tmp_path, "wb") as f:
            while True:
                chunk = await file.read(UPLOAD_CHUNK_BYTES)
                if not chunk:
                    break
                total_size += len(chunk)
                if total_size > MAX_UPLOAD_BYTES:
                    raise HTTPException(status_code=413, detail=f"文件过大，最大支持 {MAX_UPLOAD_BYTES // 1024 // 1024}MB")
                f.write(chunk)
        os.replace(tmp_path, save_path)
        _delete_file_cache(upload_dir, save_name)
    except HTTPException:
        if os.path.exists(tmp_path):
            os.remove(tmp_path)
        raise
    except Exception as exc:
        if os.path.exists(tmp_path):
            os.remove(tmp_path)
        logger.error(f"OmniData upload failed for user {current_user.id}: {exc}")
        raise HTTPException(status_code=500, detail="上传失败，请稍后重试") from exc
    finally:
        await file.close()

    elapsed = time.perf_counter() - started
    logger.info(f"  [Omni] 用户 {current_user.id} 上传: {save_name} ({total_size/1024/1024:.1f}MB, {elapsed:.2f}s)")
    return {"message": "上传成功", "filename": save_name, "size": total_size}


@router.get("/files")
def list_files(current_user: User = Depends(get_user_from_token)):
    """列出当前用户已上传的文件"""
    upload_dir = get_user_upload_dir(current_user.id)
    files = []
    for f in sorted(os.listdir(upload_dir)):
        if f.startswith(".") or f.endswith(".uploading"):
            continue
        fpath = os.path.join(upload_dir, f)
        if os.path.isfile(fpath):
            ext = os.path.splitext(f)[1].lower()
            files.append({
                "filename": f,
                "size": os.path.getsize(fpath),
                "ext": ext,
            })
    return {"files": files}


@router.delete("/files/{filename:path}")
def delete_file(
    filename: str,
    current_user: User = Depends(get_user_from_token),
):
    """删除当前用户的一个文件"""
    upload_dir = get_user_upload_dir(current_user.id)
    safe_path = _resolve_under(upload_dir, filename)
    if not os.path.exists(safe_path):
        raise HTTPException(status_code=404, detail="文件不存在")
    os.remove(safe_path)
    _delete_file_cache(upload_dir, filename)
    return {"message": "删除成功"}


@router.get("/preview/{filename:path}")
def preview_file(
    filename: str,
    current_user: User = Depends(get_user_from_token),
):
    """预览文件内容，支持上传文件（CSV/XLSX/SQLite/DB/JSON/PDF）和生成文件（PNG/CSV/JSON）"""
    upload_dir = get_user_upload_dir(current_user.id)
    fpath = _resolve_under(upload_dir, filename)
    is_upload_file = os.path.exists(fpath)
    if not is_upload_file:
        gen_dir = get_user_generated_dir(current_user.id)
        fpath = _resolve_under(gen_dir, filename)
        if not os.path.exists(fpath):
            raise HTTPException(status_code=404, detail="文件不存在")

    ext = os.path.splitext(filename)[1].lower()
    if is_upload_file and ext == ".pdf":
        return {
            "kind": "pdf",
            "columns": [],
            "rows": [],
            "shape": None,
            "dtypes": {},
            "downloadUrl": f"/api/omni/download/{filename}",
            "message": "PDF 预览使用浏览器内置阅读器，不抽取文本。",
        }
    if is_upload_file and ext in ALLOWED_EXTENSIONS:
        return _get_file_cache(upload_dir, filename).get("preview") or {"columns": [], "rows": [], "message": "暂无预览"}
    if ext in (".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg", ".bmp"):
        download_url = f"/api/omni/generated/{filename}"
        return {
            "columns": [], "rows": [], "shape": None, "dtypes": {},
            "imageUrl": download_url,
            "message": "生成的图表"
        }
    try:
        import pandas as pd
        if ext == ".csv":
            df = pd.read_csv(fpath, nrows=200)
        elif ext in (".xlsx", ".xls"):
            df = pd.read_excel(fpath, nrows=200)
        elif ext == ".json":
            df = _read_json_dataframe(fpath)
        elif ext in (".sqlite", ".db"):
            import sqlite3
            conn = sqlite3.connect(fpath)
            try:
                tables = pd.read_sql("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name", conn)
                if tables.empty:
                    return {"columns": [], "rows": [], "message": "数据库中没有表"}
                first_table = tables.iloc[0]["name"]
                df = pd.read_sql(f'SELECT * FROM "{first_table}" LIMIT 200', conn)
            finally:
                conn.close()
        else:
            return {
                "columns": [], "rows": [], "shape": None, "dtypes": {},
                "downloadUrl": f"/api/omni/generated/{filename}",
                "message": f"不支持预览 {ext} 文件，可直接下载"
            }
        return _preview_dataframe(df)
    except Exception as e:
        return {"columns": [], "rows": [], "message": f"预览失败: {e}"}


@router.get("/download/{filename:path}")
def download_uploaded_file(
    filename: str,
    current_user: User = Depends(get_user_from_token),
):
    """下载/预览当前用户上传的原始文件。"""
    upload_dir = get_user_upload_dir(current_user.id)
    fpath = _resolve_under(upload_dir, filename)
    if not os.path.exists(fpath) or not os.path.isfile(fpath):
        raise HTTPException(status_code=404, detail="文件不存在")
    ext = os.path.splitext(filename)[1].lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(status_code=400, detail="不支持下载的文件类型")
    if ext == ".pdf":
        return FileResponse(fpath, media_type="application/pdf", filename=filename, content_disposition_type="inline")
    return FileResponse(fpath, media_type="application/octet-stream", filename=filename)


@router.post("/execute")
async def execute_code_endpoint(
    req: ExecuteRequest,
    current_user: User = Depends(get_user_from_token),
):
    """在当前用户环境中执行 Python 代码"""
    result = _execute_with_dependency_repair(req.code, user_id=current_user.id, timeout=req.timeout or 60)
    return result


# ──────────── SSE Analyze Stream ────────────

def _sse_message(data: dict) -> str:
    return f"data: {json.dumps(data, ensure_ascii=False)}\n\n"


def _summarize_execution_error(exec_result: dict, stdout_limit: int = 2000, stderr_limit: int = 3000) -> dict:
    stdout = exec_result.get("stdout", "") or ""
    stderr = exec_result.get("stderr", "") or ""
    combined = "\n".join(filter(None, [stderr, stdout]))
    missing_module = detect_missing_module(combined)
    return {
        "stdout": stdout[:stdout_limit],
        "stderr": stderr[:stderr_limit],
        "combined": combined[: stdout_limit + stderr_limit],
        "missing_module": missing_module,
        "requirement": requirement_for_module(missing_module),
    }


def _build_dependency_avoidance_note(missing_module: str | None) -> str:
    if not missing_module or requirement_for_module(missing_module):
        return ""
    return f"""

特别注意：当前错误显示缺失模块 `{missing_module}`，且它不在自动安装白名单中。
- 不要再 import 或使用 `{missing_module}`。
- 不要建议 pip install，也不要换另一个同类冷门包。
- 请用已可用库或标准库重写，优先使用 pandas、numpy、scipy、sklearn、statsmodels、matplotlib、seaborn、plotly、duckdb、polars、openpyxl、pyarrow、PyMuPDF、pypdf、altair、networkx、missingno、wordcloud、rapidfuzz、pyjanitor、jieba、opencc。
- 如果无法完全复现原方案，请给出更简单但有用的近似分析，不要因为缺少该包而失败。"""


def _code_imports_forbidden_module(code: str, module: str | None) -> bool:
    if not code or not module:
        return False
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return False
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name.split(".")[0] == module:
                    return True
        elif isinstance(node, ast.ImportFrom):
            if (node.module or "").split(".")[0] == module:
                return True
    return False


def _execute_with_dependency_repair(code: str, user_id: int, timeout: int | None = None) -> dict:
    """Execute code once, auto-install one whitelisted missing dependency, then retry once."""
    result = execute_code(code, user_id=user_id, timeout=timeout or 60)
    if result.get("success"):
        return result

    combined_output = "\n".join(filter(None, [result.get("stderr", ""), result.get("stdout", "")]))
    missing_module = detect_missing_module(combined_output)
    if not missing_module:
        return result

    requirement = requirement_for_module(missing_module)
    if not requirement:
        result["dependency_repair"] = {
            "attempted": False,
            "installed": False,
            "retried": False,
            "module": missing_module,
            "requirement": None,
            "message": f"缺失模块 {missing_module} 不在自动安装白名单中",
        }
        return result

    repair = install_missing_module(missing_module)
    repair_data = repair.to_dict()
    if repair.installed:
        retry_result = execute_code(code, user_id=user_id, timeout=timeout or 60)
        repair_data["retried"] = True
        retry_result["dependency_repair"] = repair_data
        return retry_result

    result["dependency_repair"] = repair_data
    return result


def _format_omni_history(history: list[dict]) -> str:
    """Format recent Workspace history as a short-term memory block."""
    if not history:
        return ""

    lines = []
    for item in history[-6:]:
        role = "用户" if item.get("role") == "user" else "助手"
        text = item.get("query") or item.get("insights") or ""
        text = _truncate_text(str(text).strip(), 900)
        if not text:
            continue
        lines.append(f"[{role}] {text}")
    return "\n".join(lines)


def _list_recent_generated_files(user_id: int, limit: int = 10) -> list[dict]:
    """List recent generated artifacts for workspace state memory."""
    gen_dir = get_user_generated_dir(user_id)
    items = []
    for filename in os.listdir(gen_dir):
        fpath = os.path.join(gen_dir, filename)
        if not os.path.isfile(fpath):
            continue
        try:
            stat = os.stat(fpath)
        except OSError:
            continue
        ext = os.path.splitext(filename)[1].lower()
        if ext not in {".csv", ".xlsx", ".xls", ".json", ".md", ".txt", ".png", ".jpg", ".jpeg", ".webp"}:
            continue
        items.append({
            "filename": filename,
            "size": stat.st_size,
            "mtime": stat.st_mtime,
        })
    items.sort(key=lambda item: item["mtime"], reverse=True)
    return items[:limit]


def _build_omni_memory_block(history: list[dict], generated_files: list[dict], selected_files: list[str]) -> str:
    """Build layered memory for OmniData prompts."""
    history_text = _format_omni_history(history)
    generated_text = "\n".join(
        f"- {item['filename']}（{max(1, item['size'] // 1024)} KB）"
        for item in generated_files
    )
    selected_text = ", ".join(selected_files) if selected_files else "本轮未选择文件"

    parts = [
        "【Workspace 上下文管理】",
        "上下文优先级：当前用户请求 > 当前选中文件 > 最近对话 > 最近生成文件 > 知识库。历史上下文只用于消解“刚才/继续/上一次”等指代，不要覆盖当前明确要求。",
        f"当前选中文件：{selected_text}",
    ]
    if generated_text:
        parts.append("最近可复用的生成文件（如用户说“刚才生成的表/图/文件”，优先从这里选择）：\n" + generated_text)
    if history_text:
        parts.append("最近对话窗口（短期记忆）：\n" + history_text)
    return _truncate_text("\n\n".join(parts), 5000)


def _build_omni_history_result(mode: str, output_type: str, success: bool, report_text: str, exec_result: dict) -> dict:
    """Convert an OmniData turn into the existing chat history result shape."""
    return {
        "success": success,
        "message": "OmniData 分析完成" if success else "OmniData 分析失败",
        "data": {
            "intent": f"omni:{mode}:{output_type}",
            "sql_query": None,
            "sql_error": (exec_result.get("stderr") or exec_result.get("error")) if not success else None,
        },
        "charts": [],
        "insights": _truncate_text(report_text or exec_result.get("stdout") or "", 12000),
    }


def _build_auto_chart_fallback_code(filename: str) -> str:
    """Build a conservative fallback chart when the LLM skipped visualization in auto mode."""
    safe_filename = json.dumps(filename, ensure_ascii=False)
    return f'''
import os
import pandas as pd
import matplotlib.pyplot as plt

try:
    df = load_data({safe_filename})
    if df.empty:
        print("[AutoChart] 数据为空，跳过自动图表。")
    else:
        numeric_cols = df.select_dtypes(include="number").columns.tolist()
        object_cols = [c for c in df.columns if c not in numeric_cols]
        date_col = None
        for col in df.columns:
            parsed = pd.to_datetime(df[col], errors="coerce")
            if parsed.notna().sum() >= max(3, int(len(df) * 0.5)):
                date_col = col
                df["__auto_date__"] = parsed
                break

        fig, ax = plt.subplots(figsize=(10, 5))
        title = "自动生成图表"
        if date_col and numeric_cols:
            value_col = numeric_cols[0]
            trend = df.dropna(subset=["__auto_date__"]).copy()
            trend["__period__"] = trend["__auto_date__"].dt.to_period("M").astype(str)
            series = trend.groupby("__period__")[value_col].sum().sort_index().tail(12)
            series.plot(kind="line", marker="o", ax=ax)
            title = f"图1：{{value_col}} 月度趋势"
            ax.set_xlabel("月份")
            ax.set_ylabel(value_col)
        elif object_cols and numeric_cols:
            category_col = object_cols[0]
            value_col = numeric_cols[0]
            grouped = df.groupby(category_col)[value_col].sum().sort_values(ascending=False).head(10)
            grouped.plot(kind="bar", ax=ax)
            title = f"图1：按{{category_col}}对比{{value_col}} Top 10"
            ax.set_xlabel(category_col)
            ax.set_ylabel(value_col)
            plt.xticks(rotation=30, ha="right")
        elif numeric_cols:
            value_col = numeric_cols[0]
            df[value_col].dropna().head(5000).plot(kind="hist", bins=20, ax=ax)
            title = f"图1：{{value_col}} 分布"
            ax.set_xlabel(value_col)
            ax.set_ylabel("频数")
        else:
            counts = df.iloc[:, 0].astype(str).value_counts().head(10)
            counts.plot(kind="bar", ax=ax)
            title = f"图1：{{df.columns[0]}} 频数 Top 10"
            ax.set_xlabel(df.columns[0])
            ax.set_ylabel("频数")
            plt.xticks(rotation=30, ha="right")

        ax.set_title(title)
        ax.grid(axis="y", alpha=0.25)
        plt.tight_layout()
        plt.savefig(os.path.join(GENERATED_DIR, "auto_chart_summary.png"))
        print(f"[AutoChart] 模型未生成图表，系统已补充：{{title}}。")
except Exception as exc:
    print(f"[AutoChart] 自动补图失败：{{exc}}")
'''


async def analyze_stream_generator(req: AnalyzeRequest, user_id: int, session_id: Optional[str] = None, history: Optional[list[dict]] = None):
    """Agent 流式分析：Understand → Execute → Report（用户隔离）"""
    try:
        llm = get_llm()
        upload_dir = get_user_upload_dir(user_id)
        get_user_generated_dir(user_id)
        history = history or []
        yield _sse_message({"type": "session", "session_id": session_id})

        selected_files = []
        for fn in req.files:
            try:
                fpath = _resolve_under(upload_dir, fn)
            except HTTPException:
                continue
            if os.path.exists(fpath):
                selected_files.append(fn)

        mode = (req.mode or "analysis").lower()
        if mode not in {"analysis", "transform"}:
            mode = "analysis"
        output_type = (req.output_type or "auto").lower()
        if output_type not in {"auto", "report", "chart", "table", "file"}:
            output_type = "auto"

        # ==================== 线上文件搜索逻辑 ====================
        ONLINE_SEARCH_KEYWORDS = {
            "搜索", "网上", "线上", "下载", "最新", "最近",
            "财报", "年报", "数据", "报告", "报表", "统计",
            "2024", "2025", "2026", "2023",
            "pdf", "PDF", "csv", "CSV", "excel", "Excel"
        }

        # 判断是否需要线上搜索
        query_lower = req.query.lower()
        need_online_search = (
            not selected_files  # 用户没传文件时优先考虑线上搜索
            or any(keyword in req.query for keyword in ONLINE_SEARCH_KEYWORDS)
            or any(keyword in query_lower for keyword in {"pdf", "csv", "excel"})
        )

        if need_online_search:
            yield _sse_message({"type": "status", "stage": "understand", "message": "🔍 正在全网搜索相关数据文件..."})

            try:
                searcher = get_web_file_searcher()

                # 智能判断文件类型
                target_type = None
                if "pdf" in query_lower:
                    target_type = "pdf"
                elif "csv" in query_lower:
                    target_type = "csv"
                elif "excel" in query_lower or "表格" in req.query:
                    target_type = "excel"

                # ── 异步包装：避免同步 Playwright 阻塞事件循环 ──
                search_files = await asyncio.to_thread(
                    searcher.search_files, req.query, file_type=target_type, max_results=5
                )

                if search_files:
                    yield _sse_message({
                        "type": "status",
                        "stage": "understand",
                        "message": f"✅ 找到 {len(search_files)} 个相关文件，正在下载最相关的..."
                    })

                    # 下载第一个文件（同样异步包装）
                    first_file = search_files[0]
                    downloaded_name = await asyncio.to_thread(
                        searcher.download_file, first_file['url'], upload_dir
                    )

                    if downloaded_name:
                        selected_files.append(downloaded_name)
                        yield _sse_message({
                            "type": "status",
                            "stage": "understand",
                            "message": f"📥 已下载: {first_file['title']}"
                        })
                        logger.info(f"  [Omni] 线上文件下载成功: {downloaded_name}")
                    else:
                        yield _sse_message({
                            "type": "status",
                            "stage": "understand",
                            "message": "⚠️ 文件下载失败，将尝试其他方式..."
                        })
                else:
                    yield _sse_message({
                        "type": "status",
                        "stage": "understand",
                        "message": "未找到可直接下载的文件，将基于现有数据进行分析..."
                    })
            except Exception as e:
                logger.warning(f"  [Omni] 线上搜索失败: {e}")
                yield _sse_message({
                    "type": "status",
                    "stage": "understand",
                    "message": "线上搜索暂时不可用，将继续现有任务..."
                })
        # ============================================================

        # ====================================================================
        # 🧠 多智能体模式 - 7个专业智能体协作完成分析
        # ====================================================================
        MULTI_AGENT_KEYWORDS = {"多智能体", "多代理", "多agent", "深度分析", "专业分析", "详细分析"}
        use_multi_agent = (
            any(keyword in req.query for keyword in MULTI_AGENT_KEYWORDS)
            or len(selected_files) > 1  # 多文件自动启用多智能体
            or mode == "transform"  # 数据清洗模式需要更严谨的处理
        )

        if use_multi_agent:
            yield _sse_message({
                "type": "status",
                "stage": "multi_agent",
                "message": "🧠 已启用多智能体协作模式（7位专家为您服务）..."
            })

            # 构建文件上下文
            file_contexts = []
            for fn in selected_files:
                context = _describe_file_context(upload_dir, fn)
                file_contexts.append(_truncate_text(context, FILE_CONTEXT_CHAR_LIMIT))
            file_block = "\n\n---\n\n".join(file_contexts) if file_contexts else "本次任务未选择文件。"

            # 状态消息队列
            status_queue = []

            def status_callback(status):
                msg = _sse_message({
                    "type": "status",
                    "stage": status.get("stage", ""),
                    "message": status.get("message", "")
                })
                status_queue.append(msg)

            # 执行多智能体 ReAct 工作流
            react_status_queue = []

            def react_ma_callback(status):
                stage = status.get("stage", "")
                message = status.get("message", "")
                if stage == "react_thought":
                    msg = _sse_message({"type": "react_thought", "thought": message})
                else:
                    msg = _sse_message({"type": "status", "stage": stage, "message": message})
                react_status_queue.append(msg)

            ma_react = MultiAgentReAct(
                user_id=user_id,
                upload_dir=upload_dir,
                generated_dir=GENERATED_DIR,
                status_callback=react_ma_callback,
            )

            ma_task = asyncio.create_task(ma_react.run(
                query=req.query,
                selected_files=selected_files,
                file_block=file_block,
                mode=mode,
                output_type=output_type,
            ))

            while not ma_task.done():
                while react_status_queue:
                    yield react_status_queue.pop(0)
                await asyncio.sleep(0.1)

            while react_status_queue:
                yield react_status_queue.pop(0)

            result = ma_task.result()

            # 推送完整 ReAct 轨迹
            if result.get("react_trace"):
                yield _sse_message({"type": "react_trace", "trace": result["react_trace"]})

            # 返回最终报告
            yield _sse_message({
                "type": "token",
                "text": result.get("final_report", ""),
                "session_id": session_id
            })

            if session_id:
                try:
                    history_result = _build_omni_history_result(
                        mode,
                        output_type,
                        result.get("success", False),
                        result.get("final_report", ""),
                        {"generated_files": result.get("generated_files", [])}
                    )
                    append_assistant_message_by_session_id(
                        user_id, session_id, history_result,
                        is_error=not result.get("success", False)
                    )
                except Exception as e:
                    logger.warning(f"多智能体历史保存失败: {e}")

            yield _sse_message({
                "type": "stage",
                "stage": "complete",
                "generated_files": result.get("generated_files", []),
                "downloaded_files": result.get("downloaded_files", []),
                "execution_time": result.get("execution_time", 0),
                "used_multi_agent": True,
                "session_id": session_id
            })
            yield _sse_message({"type": "done", "session_id": session_id})
            return

        # ============================================================
        # Stage 0: File context
        yield _sse_message({"type": "status", "stage": "understand", "message": "📥 已接收任务，正在读取文件结构..."})
        file_contexts = []
        context_started = time.perf_counter()
        for fn in selected_files:
            file_started = time.perf_counter()
            context = _describe_file_context(upload_dir, fn)
            file_contexts.append(_truncate_text(context, FILE_CONTEXT_CHAR_LIMIT))
            logger.info(f"  [Omni] 文件上下文 {fn}: {time.perf_counter() - file_started:.2f}s")
        if selected_files:
            logger.info(f"  [Omni] 用户 {user_id} 读取 {len(selected_files)} 个文件上下文耗时 {time.perf_counter() - context_started:.2f}s")
        file_block = "\n\n---\n\n".join(file_contexts) if file_contexts else "本次任务未选择文件。"
        file_block = _truncate_text(file_block, FILE_BLOCK_CHAR_LIMIT)
        generated_context_files = _list_recent_generated_files(user_id)
        memory_block = _build_omni_memory_block(history, generated_context_files, selected_files)

        # ── Stage 1: Understand & Generate Code ──
        yield _sse_message({"type": "status", "stage": "understand", "message": "📖 正在理解数据分析需求..."})

        schema_details = [_schema_instruction(upload_dir, fn) for fn in selected_files]
        schema_block = "\n".join(schema_details) if schema_details else "# 本次任务无文件数据"
        mode_instruction = """
- 当前模式：智能数据分析（analysis）
  * 只读分析，不要修改上传的原始文件。
  * 重点输出数据概览、质量问题、关键趋势、相关性、异常点和业务洞察。
""" if mode == "analysis" else """
- 当前模式：智能数据编辑（transform）
  * 目标是清洗、合并、过滤、派生字段或重塑用户数据。
  * 必须把处理后的结果保存到 GENERATED_DIR，例如 result.csv。
  * 最终回答里要明确说明生成的新文件名、关键处理规则和字段变化。
"""
        output_instruction = {
            "auto": "根据任务自动选择报告、图表、表格或文件输出。",
            "report": "优先生成结构化 Markdown 报告；如有必要再附图表。",
            "chart": "必须至少保存 1 张关键 PNG 图表到 GENERATED_DIR，并解释图表含义。",
            "table": "必须保存 1 个结果 CSV 到 GENERATED_DIR，并说明字段含义。",
            "file": "必须生成可下载文件（CSV/PNG/JSON/Markdown 均可，按任务选择）。",
        }[output_type]
        # RAG 已禁用：避免每次请求都调用 embeddings API（知识库未配置时始终 404）
        rag_context = ""

        requires_code = mode == "transform" or output_type in {"chart", "table", "file"}
        if output_type == "auto" and mode == "analysis":
            intent_prompt = f"""请判断用户这次请求是否必须执行 Python 代码。

用户问题：{req.query}
已选文件：{selected_files}
文件上下文：
{file_block}

如果用户要求计算统计结果、生成图表、生成表格、保存文件、清洗转换数据、基于完整数据做聚合分析，则需要代码。
如果用户让你“分析数据/找趋势/做对比/看分布/找异常/给业务洞察”，且已选择数据文件，通常需要代码，即使用户没有明确说“生成图表”。
如果用户只是询问字段含义、数据能分析什么、如何提问、解释文件结构、给建议或聊天，则不需要代码。

只输出 JSON：{{"requires_code": true/false, "reason": "简短原因"}}
"""
            try:
                intent_resp = llm.invoke([
                    {"role": "system", "content": "你是数据分析任务路由器，只输出合法 JSON。"},
                    {"role": "user", "content": intent_prompt},
                ])
                intent_text = intent_resp.content if hasattr(intent_resp, 'content') else str(intent_resp)
                intent_text = intent_text.replace("```json", "").replace("```", "").strip()
                intent = json.loads(intent_text)
                requires_code = bool(intent.get("requires_code", False))
                logger.info(f"  [Omni] requires_code={requires_code}: {intent.get('reason', '')}")
            except Exception as intent_exc:
                logger.warning(f"OmniData intent classification failed; defaulting to code path: {intent_exc}")
                requires_code = True

        auto_chart_required = (
            requires_code
            and output_type == "auto"
            and mode == "analysis"
            and bool(selected_files)
        )
        auto_chart_instruction = """
- 本次自动判断结果：需要生成图表。虽然用户没有明确说“生成图表”，但这是数据分析任务，至少保存 1 张、最多 3 张最能支撑结论的 PNG 图表到 GENERATED_DIR。
- 最终报告必须引用这些图表，例如“图1 展示……”，并在图表引用附近解释图中结论。
""" if auto_chart_required else """
- 本次自动判断结果：只有当图表能明显增强表达时才生成；如果不生成图表，必须说明原因。
"""

        if requires_code:
            yield _sse_message({"type": "status", "stage": "understand", "message": "正在生成可执行分析代码..."})

        code_gen_prompt = f"""你是一个精通 Python 数据分析的数据科学家，正在驱动一个自动化数据工作台。

## 任务配置
{mode_instruction}
- 输出目标：{output_type} — {output_instruction}
- 自动可视化策略：当输出目标为 auto 且任务包含趋势、对比、分布、构成、排名、异常、相关性、业务表现等分析时，你需要自行判断是否生成图表；只要图表能让结论更清楚，就应生成 1-3 张最合适的 PNG 图表，不需要用户明确要求“生成图表”。
{auto_chart_instruction}

## 线上文件搜索能力
系统已集成全网文件搜索与自动下载功能：
1. **自动搜索触发**：当用户提到"搜索"、"网上"、"下载"、"最新"、"财报"、"年报"、"2024"等关键词，或未上传文件时，系统已自动完成全网搜索并下载最相关的文件
2. **支持文件类型**：PDF、CSV、Excel、JSON 等可分析数据文件
3. **透明使用**：搜索到的文件自动加入工作区，与用户本地上传文件使用方式完全一致
4. **来源说明**：通过百度搜索引擎检索权威网站公开数据

## PDF 表格提取功能说明
系统已集成 DeepSeek-OCR 支持，可处理以下类型的 PDF：
1. **文本型 PDF**：使用 PyMuPDF 直接提取文本和表格
2. **扫描件/图片型 PDF**：使用 DeepSeek-OCR API 进行光学字符识别并提取表格
3. **表格访问方式**：
   - `doc = load_pdf("filename.pdf")` 返回的字典中包含 `tables` 字段
   - 每个表格包含：`page`（页码）、`table_index`（表格索引）、`headers`（列名列表）、`data`（数据行列表）
   - 可直接将表格数据转换为 DataFrame：`df = pd.DataFrame(tbl["data"], columns=tbl["headers"])`

**代码示例 - 提取表格并保存为 CSV（推荐使用便捷函数）：**

最简单的方式（一行代码搞定）：
```python
import pandas as pd
import os

# 提取第 6 页的第 1 个表格（table_index=0），自动保存为 CSV
df = extract_table_to_csv("filename.pdf", page_num=6, table_index=0)

# 如需自定义输出文件名
df = extract_table_to_csv("filename.pdf", page_num=6, output_name="实验结果.csv")

# 提取所有表格到不同的 CSV 文件
doc = load_pdf("filename.pdf")
for i, tbl in enumerate(doc['tables']):
    df = pd.DataFrame(tbl['data'], columns=tbl['headers'])
    filename = "table_page" + str(tbl['page']) + "_" + str(i) + ".csv"
    df.to_csv(os.path.join(GENERATED_DIR, filename), index=False)
```

**重要提示：**
- 用户请求中的"第6页"等页码信息应直接填入 `page_num=` 参数
- 总是先检查 PDF 中有哪些页有表格：`print([t['page'] for t in doc['tables']])`
- 代码必须放在 `<python_code_block>` 标签内，确保语法正确

## 数据文件上下文
{file_block}

## Workspace 会话上下文
{memory_block}

## 用户问题
{req.query}

## 知识库检索上下文
{rag_context or '未命中额外知识库内容；请基于数据文件上下文完成分析。'}

## 自动图表选择模板
- 时间字段/月份/日期趋势 → 折线图 line；如果强调累计或规模变化，可用面积图 area。
- 类别对比/Top N/渠道、地区、品类表现 → 柱状图 bar，默认 Top 10/Top 15。
- 占比构成且类别 ≤ 7 → 饼图 pie；类别过多时先合并“其他”或改柱状图。
- 两个数值变量关系 → 散点图 scatter。
- 星期×小时、地区×品类等二维交叉强度 → 热力图 heatmap。
- 转化环节/漏斗过程 → 漏斗图 funnel。
- 多指标综合对比 → 雷达图 radar。
- 层级占比 → 矩形树图 treemap。
- 如果任务没有明显可视化价值，才只输出文字报告。
- 多个关键结论需要不同视角时，可以生成 2-3 张图；每张图必须文件名语义清晰，并在最终报告中用“图1/图2/图3”逐一解释。

## 数据读取方式
执行环境中已经预定义：
- `UPLOAD_DIR`：用户上传文件目录
- `GENERATED_DIR`：结果文件保存目录
- `plt`：已配置 Agg 后端和中文字体的 matplotlib.pyplot
- `load_data(filename, table=None, **kwargs)`：自动读取 CSV / Excel / JSON / SQLite 首张表或指定表
- `load_pdf(filename, max_pages=20, max_chars=20000)`：读取文本型 PDF，返回包含 text/page_count/pages_read/metadata/truncated 的 dict
- `list_sqlite_tables(filename)`：列出 SQLite 数据库表名
- 读取最近生成文件时，可使用 `pd.read_csv(os.path.join(GENERATED_DIR, "文件名.csv"))`、`pd.read_excel(...)` 或 `pd.read_json(...)`；生成文件不在 `UPLOAD_DIR` 中。

推荐读取语句：
{schema_block}

## 强制规则
1. 本次是否需要执行代码：{requires_code}。
2. 如果不需要执行代码，只输出面向用户的中文说明/建议/字段解读，不要输出 `<python_code_block>`，不要编造实际计算结果。
3. 如果需要执行代码，表格/数据库使用 `load_data()`，PDF 使用 `load_pdf()`，必要时才使用 `os.path.join(UPLOAD_DIR, filename)`；禁止硬编码绝对路径。
4. 如果需要执行代码，所有产物必须保存到 `GENERATED_DIR`，例如 `plt.savefig(os.path.join(GENERATED_DIR, "chart.png"), dpi=150, bbox_inches="tight")` 或 `df.to_csv(os.path.join(GENERATED_DIR, "result.csv"), index=False)`。
5. 图表只展示最重要的数据子集：Top 10/Top 15；类别太多要合并为“其他”。
6. 读取数据后先处理缺失值、重复值、异常值和类型转换问题，避免绘图或聚合失败。
7. 如果输出目标是 chart/table/file，必须实际生成对应文件；如果输出目标是 auto 且图表有助于表达结论，也必须保存 PNG 图表到 GENERATED_DIR。生成多张图时必须分别保存为语义化文件名，例如 channel_sales.png、monthly_trend.png。
8. 回答内容中绝对不要展示任何 Python 代码；需要执行代码时，Python 代码必须放在最后单独的 `<python_code_block>` 标签内。
9. 代码必须完整可执行，包含必要 import，但不要覆盖 `UPLOAD_DIR`、`GENERATED_DIR`、`plt`、`load_data`、`load_pdf`。
10. 服务器资源有限（4核4G）：禁止 multiprocessing/joblib 并行、禁止网络请求、禁止递归/暴力嵌套循环处理大表。
11. 默认使用 `load_data("文件名")` 读取受控行数；大 Excel 会按服务端上限抽样读取。如需全量精确聚合，建议用户转 CSV/SQLite 或缩小文件后再分析。
12. 图表最多生成 3 张，figsize 不超过 (10, 6)，dpi 不超过 120；画图前必须先聚合/采样，严禁对几十万点直接散点绘图。
13. stdout 只输出关键摘要，不要 print(df) 或 print 大数组；结果明细应保存为 CSV。
14. PDF 适合摘要、要点提取、条款/指标查找和跨文档对比；如果 PDF 无可提取文本，请说明它可能是扫描件，需要 OCR。
15. 最终报告必须图文/表文自洽：正文提到“图1/图2/图3”时，紧接着解释该图展示什么、关键结论是什么；需要展示小型结果表时，直接在正文中输出 Markdown 表格，不要只说“如下表”却不展示表格。

## 回答结构
### 数据分析结果与业务洞察
1. 数据概览/处理目标
2. 关键发现或处理步骤
3. 生成结果文件（如有）
4. 下一步建议

请按照上述要求输出。"""

        collected = ""
        try:
            for chunk in llm.stream([
                {"role": "system", "content": "你是专业的数据科学顾问与 Python 工程师。"},
                {"role": "user", "content": code_gen_prompt},
            ]):
                text = getattr(chunk, 'content', str(chunk))
                if text:
                    collected += text
        except (AttributeError, TypeError):
            resp = llm.invoke([
                {"role": "system", "content": "你是专业的数据科学顾问与 Python 工程师。"},
                {"role": "user", "content": code_gen_prompt},
            ])
            collected = resp.content if hasattr(resp, 'content') else str(resp)

        code_to_execute = _extract_python_code(collected)

        if requires_code and not code_to_execute:
            logger.warning("OmniData code generation returned no executable code; requesting code-only fallback")
            yield _sse_message({"type": "status", "stage": "understand", "message": "正在补全可执行分析代码..."})
            code_only_prompt = f"""上一次回复没有包含可执行 Python 代码。请重新生成完整可执行代码。

用户问题：{req.query}
任务模式：{mode}
输出目标：{output_type}

数据文件上下文：
{file_block}

推荐读取语句：
{schema_block}

硬性要求：
1. 只在 `<python_code_block>` 和 `</python_code_block>` 标签中返回完整 Python 代码，不要输出任何解释。
2. 表格/数据库使用 `load_data(...)` 读取文件，PDF 使用 `load_pdf(...)`，不要硬编码绝对路径。
3. 所有生成文件保存到 `GENERATED_DIR`。
4. 代码必须包含必要 import，但不要覆盖 `UPLOAD_DIR`、`GENERATED_DIR`、`plt`、`load_data`、`load_pdf`。
5. 服务器资源有限，先聚合或采样再绘图，图表最多 3 张。
6. stdout 只输出关键摘要，不要 print 大表。
"""
            try:
                code_only_resp = llm.invoke([
                    {"role": "system", "content": "你是严谨的 Python 数据分析代码生成器。必须只返回指定标签包裹的可执行代码。"},
                    {"role": "user", "content": code_only_prompt},
                ])
                code_only_text = code_only_resp.content if hasattr(code_only_resp, 'content') else str(code_only_resp)
                fallback_code = _extract_python_code(code_only_text)
                if fallback_code:
                    collected = f"{collected}\n\n{code_only_text}"
                    code_to_execute = fallback_code
            except Exception as fallback_exc:
                logger.warning(f"OmniData code-only fallback failed: {fallback_exc}")

        display_content = re.sub(r"<python_code_block>.*?</python_code_block>", "", collected, flags=re.DOTALL).strip()
        display_content = re.sub(r"```(?:python|py)?\n.*?```", "", display_content, flags=re.DOTALL | re.IGNORECASE).strip()
        # 代码生成阶段的自然语言初稿只用于技术详情和最终报告参考，不直接展示到对话正文，避免和最终报告重复。
        yield _sse_message({"type": "stage", "stage": "understand", "draft_content": display_content, "executable_code": code_to_execute})

        # ── Stage 2: ReAct Execute ──
        if requires_code:
            yield _sse_message({"type": "status", "stage": "execute", "message": "🧠 ReAct Agent 正在分析执行..."})

            if code_to_execute:
                # ====== Workspace ReAct Agent ======
                # 让 LLM 在循环中看到执行结果并动态决策
                react_status_queue = []

                def react_status_callback(status):
                    stage = status.get("stage", "")
                    message = status.get("message", "")
                    if stage == "react_thought":
                        # ReAct 思考过程，用专用事件类型推送
                        msg = _sse_message({
                            "type": "react_thought",
                            "thought": message,
                        })
                    else:
                        msg = _sse_message({
                            "type": "status",
                            "stage": stage,
                            "message": message,
                        })
                    react_status_queue.append(msg)

                react_agent = WorkspaceReActAgent(
                    user_id=user_id,
                    upload_dir=upload_dir,
                    generated_dir=get_user_generated_dir(user_id),
                    status_callback=react_status_callback,
                )

                agent_result = await react_agent.run(
                    query=req.query,
                    selected_files=selected_files,
                    file_block=file_block,
                    schema_block=schema_block,
                    rag_context=rag_context,
                    mode=mode,
                    output_type=output_type,
                    memory_block=memory_block,
                    initial_code=code_to_execute,
                )

                # 输出 ReAct Agent 的状态消息
                while react_status_queue:
                    yield react_status_queue.pop(0)

                # 转换结果格式（plots 为 base64 图片数据，由 agent 从 code_sandbox 传递）
                code_to_execute = agent_result["code"]
                exec_result = {
                    "success": agent_result["success"],
                    "stdout": agent_result["stdout"],
                    "stderr": agent_result["stderr"],
                    "plots": agent_result.get("plots", []),
                    "generated_files": agent_result["generated_files"],
                }

                # 推送完整 ReAct 轨迹给前端（可视化面板用）
                if agent_result.get("react_trace"):
                    yield _sse_message({
                        "type": "react_trace",
                        "trace": agent_result["react_trace"],
                    })
            else:
                exec_result = {"success": False, "stdout": "", "stderr": "模型没有生成可执行 Python 代码", "plots": [], "generated_files": []}
        else:
            yield _sse_message({"type": "status", "stage": "execute", "message": "本次问题不需要执行代码，已跳过代码运行。"})
            exec_result = {"success": True, "stdout": "本次问题不需要执行 Python 代码。", "stderr": "", "plots": [], "generated_files": []}

        if (
            auto_chart_required
            and exec_result.get("success")
            and not exec_result.get("plots")
            and selected_files
        ):
            fallback_chart_code = _build_auto_chart_fallback_code(selected_files[0])
            fallback_result = execute_code(fallback_chart_code, user_id=user_id)
            if fallback_result.get("success") and fallback_result.get("plots"):
                exec_result["plots"] = (exec_result.get("plots") or []) + fallback_result.get("plots", [])
                exec_result["generated_files"] = (exec_result.get("generated_files") or []) + fallback_result.get("generated_files", [])
                exec_result["stdout"] = "\n".join(filter(None, [exec_result.get("stdout", ""), fallback_result.get("stdout", "")]))

        dependency_repaired = False
        if not exec_result.get("success") and code_to_execute:
            combined_output = "\n".join(filter(None, [exec_result.get("stderr", ""), exec_result.get("stdout", "")]))
            missing_module = detect_missing_module(combined_output)
            requirement = requirement_for_module(missing_module)
            if missing_module and requirement:
                yield _sse_message({
                    "type": "status",
                    "stage": "execute",
                    "message": f"📦 检测到缺失依赖 {missing_module}，正在安装白名单包 {requirement}...",
                })
                install_result = install_missing_module(missing_module)
                install_data = install_result.to_dict()
                if install_result.installed:
                    yield _sse_message({
                        "type": "status",
                        "stage": "execute",
                        "message": f"✅ 依赖 {requirement} 已就绪，正在重新执行分析代码...",
                    })
                    exec_result = execute_code(code_to_execute, user_id=user_id)
                    install_data["retried"] = True
                    exec_result["dependency_repair"] = install_data
                    dependency_repaired = True
                else:
                    exec_result["dependency_repair"] = install_data
                    yield _sse_message({
                        "type": "status",
                        "stage": "execute",
                        "message": f"⚠️ 依赖 {requirement} 自动安装失败，将尝试修复代码。",
                    })
            elif missing_module:
                exec_result["dependency_repair"] = {
                    "attempted": False,
                    "installed": False,
                    "retried": False,
                    "module": missing_module,
                    "requirement": None,
                    "message": f"缺失模块 {missing_module} 不在自动安装白名单中",
                }

        # Multi-attempt self-healing: if generated code still fails, ask the LLM to repair with error history.
        repaired = False
        repair_attempts = 0
        repair_history: list[dict] = []
        avoided_dependencies: list[str] = []
        last_error_signature = ""
        repeated_error_count = 0
        while not exec_result.get("success") and code_to_execute and repair_attempts < MAX_CODE_REPAIR_ATTEMPTS:
            error_summary = _summarize_execution_error(exec_result)
            missing_module = error_summary.get("missing_module")
            requirement = error_summary.get("requirement")
            if missing_module and not requirement and missing_module not in avoided_dependencies:
                avoided_dependencies.append(missing_module)

            error_signature = (error_summary.get("stderr") or error_summary.get("stdout") or "")[-800:]
            if error_signature and error_signature == last_error_signature:
                repeated_error_count += 1
                if repeated_error_count >= 2:
                    repair_history.append({
                        "attempt": repair_attempts,
                        "success": False,
                        "message": "连续两次出现相同错误，停止自动修复以避免循环。",
                        "missing_module": missing_module,
                    })
                    break
            else:
                repeated_error_count = 0
                last_error_signature = error_signature

            repair_attempts += 1
            if missing_module and not requirement:
                yield _sse_message({
                    "type": "status",
                    "stage": "execute",
                    "message": f"🔁 正在重写代码以避开不可用依赖 {missing_module}（第 {repair_attempts}/{MAX_CODE_REPAIR_ATTEMPTS} 次）...",
                })
            else:
                yield _sse_message({
                    "type": "status",
                    "stage": "execute",
                    "message": f"🛠️ 执行失败，正在自动修复代码（第 {repair_attempts}/{MAX_CODE_REPAIR_ATTEMPTS} 次）...",
                })

            history_text = "\n\n".join(
                f"尝试 {item.get('attempt')}: success={item.get('success')} missing={item.get('missing_module')}\nstdout:\n{item.get('stdout', '')}\nstderr:\n{item.get('stderr', '')}\nmessage:\n{item.get('message', '')}"
                for item in repair_history[-3:]
            ) or "（暂无历史修复记录）"
            dependency_note = _build_dependency_avoidance_note(missing_module)
            repair_prompt = f"""下面的 Python 数据分析代码执行失败。请根据当前错误和历史错误修复它，并只在 `<python_code_block>` 标签中返回完整可执行代码。

用户问题：{req.query}
任务模式：{mode}
输出目标：{output_type}
可用文件：{selected_files}
读取方式：
{schema_block}

当前代码：
```python
{code_to_execute}
```

当前 stdout:
{error_summary.get('stdout', '')}

当前 stderr:
{error_summary.get('stderr', '')}

历史修复记录：
{history_text}

依赖修复状态：
{json.dumps(exec_result.get('dependency_repair'), ensure_ascii=False) if exec_result.get('dependency_repair') else '无'}
{dependency_note}

硬性要求：
1. 保留原分析目标；如果无法完全实现，给出更简单但有用的近似分析，避免继续失败。
2. 禁止硬编码绝对路径；表格/数据库使用 load_data(...)，PDF 使用 load_pdf(...)，SQLite 表可用 list_sqlite_tables(...）。
3. 所有产物保存到 GENERATED_DIR；不要读取 GENERATED_DIR/UPLOAD_DIR 之外的业务文件。
4. 禁止网络请求；禁止 subprocess/multiprocessing/joblib 并行；禁止读取系统环境变量或项目 .env。
5. 不要使用非白名单缺失依赖；优先使用 pandas、numpy、scipy、sklearn、statsmodels、matplotlib、seaborn、plotly、duckdb、polars、openpyxl、pyarrow、PyMuPDF、pypdf、altair、networkx、missingno、wordcloud、rapidfuzz、pyjanitor、jieba、opencc。
6. 不要 print 大表/全文；图表最多 3 张，先聚合/采样再绘图。
7. 必须返回完整可执行代码，并放在 `<python_code_block>` 标签内。"""
            try:
                repair_resp = llm.invoke([
                    {"role": "system", "content": "你是严谨的 Python 调试专家。优先让代码在受限沙箱中成功运行，不要引入不可用依赖。"},
                    {"role": "user", "content": repair_prompt},
                ])
                repair_text = repair_resp.content if hasattr(repair_resp, 'content') else str(repair_resp)
                repaired_code = _extract_python_code(repair_text)
                if not repaired_code:
                    repair_history.append({
                        "attempt": repair_attempts,
                        "success": False,
                        "message": "模型没有返回可执行修复代码。",
                        "stdout": error_summary.get("stdout", ""),
                        "stderr": error_summary.get("stderr", ""),
                        "missing_module": missing_module,
                    })
                    continue
                if repaired_code.strip() == code_to_execute.strip():
                    repair_history.append({
                        "attempt": repair_attempts,
                        "success": False,
                        "message": "模型返回的修复代码与当前代码相同。",
                        "stdout": error_summary.get("stdout", ""),
                        "stderr": error_summary.get("stderr", ""),
                        "missing_module": missing_module,
                    })
                    continue
                if missing_module and not requirement and _code_imports_forbidden_module(repaired_code, missing_module):
                    repair_history.append({
                        "attempt": repair_attempts,
                        "success": False,
                        "message": f"修复代码仍然导入不可用依赖 {missing_module}，未执行。",
                        "stdout": error_summary.get("stdout", ""),
                        "stderr": error_summary.get("stderr", ""),
                        "missing_module": missing_module,
                    })
                    exec_result = {
                        "success": False,
                        "stdout": "",
                        "stderr": f"修复代码仍然导入不可用依赖 {missing_module}",
                        "plots": [],
                        "generated_files": [],
                        "dependency_repair": exec_result.get("dependency_repair"),
                    }
                    continue

                code_to_execute = repaired_code
                repaired = True
                exec_result = execute_code(code_to_execute, user_id=user_id)
                next_summary = _summarize_execution_error(exec_result)
                repair_history.append({
                    "attempt": repair_attempts,
                    "success": bool(exec_result.get("success")),
                    "message": "修复代码执行成功" if exec_result.get("success") else "修复代码执行后仍失败",
                    "stdout": next_summary.get("stdout", ""),
                    "stderr": next_summary.get("stderr", ""),
                    "missing_module": next_summary.get("missing_module"),
                })
                if exec_result.get("success"):
                    yield _sse_message({"type": "status", "stage": "execute", "message": "✅ 自动修复成功，正在生成报告..."})
                    break
            except Exception as repair_exc:
                logger.warning(f"OmniData repair attempt {repair_attempts} failed: {repair_exc}")
                repair_history.append({
                    "attempt": repair_attempts,
                    "success": False,
                    "message": f"修复调用失败: {repair_exc}",
                    "missing_module": missing_module,
                })
                break

        yield _sse_message({
            "type": "stage",
            "stage": "execute",
            "stdout": exec_result.get("stdout", ""),
            "stderr": exec_result.get("stderr", ""),
            "success": exec_result.get("success", False),
            "plots": exec_result.get("plots", []),
            "generated_files": exec_result.get("generated_files", []),
            "executable_code": code_to_execute,
            "repaired": repaired,
            "dependency_repaired": dependency_repaired,
            "dependency_repair": exec_result.get("dependency_repair"),
            "repair_attempts": repair_attempts,
            "repair_history": repair_history,
            "avoided_dependencies": avoided_dependencies,
        })

        # ── Stage 3: Report ──
        if exec_result.get("success"):
            yield _sse_message({"type": "status", "stage": "report", "message": "📊 正在生成分析报告..."})
        else:
            yield _sse_message({"type": "status", "stage": "report", "message": "⚠️ 代码执行出错，正在生成错误报告..."})

        report_text = ""
        try:
            exec_stdout = exec_result.get("stdout", "")
            exec_stderr = exec_result.get("stderr", "")
            generated_files = exec_result.get("generated_files", [])
            today = date.today().isoformat()
            report_prompt = f"""请根据以下数据分析执行结果生成一份简洁、可执行建议明确的中文 Markdown 报告。

当前服务器日期：{today}
用户问题：{req.query}
任务模式：{mode}
输出目标：{output_type}
是否需要执行代码：{requires_code}
执行是否成功：{exec_result.get('success', False)}
自动修复过代码：{repaired}
生成文件：{generated_files or '无'}

代码生成阶段初稿（仅供理解分析意图和业务结论，不要逐字重复，不要展示其中的代码）：
{display_content[:2500] if display_content else '（无初稿摘要）'}

stdout:
{exec_stdout[:3000] if exec_stdout else '（无输出）'}

stderr:
{exec_stderr[:1500] if exec_stderr else '（无错误）'}

报告要求：
- 只输出一份最终报告，不要重复输出“数据分析结果与业务洞察”等同一段内容。
- 先给结论，再给依据。
- 如果有生成图表，正文必须按“图1/图2/图3”逐一引用并解释关键发现，图表会被前端嵌入到对应文字段落附近。
- 如果正文写“如下表/见下表”，必须紧接着输出 Markdown 表格。
- 如果有生成文件，用列表说明文件名和用途。
- 如果不需要执行代码，请直接基于文件上下文、用户问题和代码生成阶段初稿回答，不要把“未执行代码”描述成失败。
- 如果失败，说明失败原因和用户可以怎么调整需求/数据。
- 不要展示 Python 代码，也不要展示 <python_code_block> 标签。
- 不要编造报告生成时间；如果需要写时间，只能写“报告生成日期：{today}”，否则不要写报告时间。"""
            report_resp = llm.invoke([
                {"role": "system", "content": "你是专业的数据分析师。"},
                {"role": "user", "content": report_prompt},
            ])
            report_text = report_resp.content if hasattr(report_resp, 'content') else str(report_resp)
            yield _sse_message({"type": "token", "text": "\n\n---\n\n### 📋 分析报告\n\n" + report_text, "session_id": session_id})
        except Exception:
            report_text = "分析执行完成。"
            yield _sse_message({"type": "token", "text": "\n\n---\n\n" + report_text, "session_id": session_id})

        if session_id:
            try:
                history_result = _build_omni_history_result(
                    mode,
                    output_type,
                    bool(exec_result.get("success")),
                    report_text,
                    exec_result,
                )
                append_assistant_message_by_session_id(user_id, session_id, history_result, is_error=not bool(exec_result.get("success")))
            except Exception:
                logger.warning("OmniData history save failed", exc_info=True)

        yield _sse_message({"type": "stage", "stage": "report", "generated_files": exec_result.get("generated_files", []), "session_id": session_id})
        yield _sse_message({"type": "done", "session_id": session_id})

    except Exception as e:
        logger.error(f"OmniData stream error: {e}", exc_info=True)
        yield _sse_message({"type": "error", "message": str(e)})


@router.post("/analyze/stream")
async def analyze_stream(
    req: AnalyzeRequest,
    current_user: User = Depends(get_user_from_token),
    chat_db: Session = Depends(get_chat_db),
):
    """Agent 端到端分析流（用户隔离）"""
    if not req.query or not req.query.strip():
        raise HTTPException(status_code=400, detail="分析需求不能为空")

    session = get_or_create_session(chat_db, current_user.id, req.session_id, req.query)
    history = load_recent_history(chat_db, current_user.id, session.id, limit=6)
    append_user_message(chat_db, session, req.query)

    return StreamingResponse(
        analyze_stream_generator(req, user_id=current_user.id, session_id=session.id, history=history),
        media_type="text/event-stream",
    )


# ──────────── Generated Files ────────────

@router.get("/generated")
def list_generated(current_user: User = Depends(get_user_from_token)):
    """列出当前用户生成的文件"""
    gen_dir = get_user_generated_dir(current_user.id)
    files = []
    for f in sorted(os.listdir(gen_dir)):
        fpath = os.path.join(gen_dir, f)
        if os.path.isfile(fpath):
            files.append({
                "filename": f,
                "size": os.path.getsize(fpath),
            })
    return {"files": files}


@router.get("/generated/{filename:path}")
def download_generated(
    filename: str,
    current_user: User = Depends(get_user_from_token),
):
    """下载当前用户生成的某个文件"""
    gen_dir = get_user_generated_dir(current_user.id)
    safe_path = _resolve_under(gen_dir, filename)
    if not os.path.exists(safe_path):
        raise HTTPException(status_code=404, detail="文件不存在")
    return FileResponse(safe_path, filename=filename)


# ──────────── PDF OCR & Table Extraction ────────────

class ExtractTablesRequest(BaseModel):
    filename: str
    max_pages: Optional[int] = 30
    use_ocr: Optional[bool] = None  # None = auto, True = force OCR, False = no OCR


@router.post("/extract-tables")
def extract_pdf_tables(
    req: ExtractTablesRequest,
    current_user: User = Depends(get_user_from_token),
):
    """专门提取 PDF 中的表格，支持 OCR 处理扫描件"""
    upload_dir = get_user_upload_dir(current_user.id)
    path = _resolve_under(upload_dir, req.filename)

    if not os.path.exists(path):
        raise HTTPException(status_code=404, detail="文件不存在")
    if os.path.splitext(req.filename)[1].lower() != ".pdf":
        raise HTTPException(status_code=400, detail="仅支持 PDF 文件")

    max_pages = max(1, min(req.max_pages or 30, PDF_MAX_PAGES))
    use_ocr = req.use_ocr

    # 先尝试文本方式提取
    tables = []
    used_ocr = False
    page_count = 0
    text_extracted = ""

    try:
        import fitz
        doc = fitz.open(path)
        page_count = doc.page_count

        if use_ocr is not True:
            for page_index in range(min(max_pages, len(doc))):
                page = doc.load_page(page_index)
                try:
                    page_tables = page.find_tables()
                    if page_tables and page_tables.tables:
                        for tbl_idx, tbl in enumerate(page_tables.tables):
                            try:
                                df = tbl.to_pandas()
                                tables.append({
                                    "page": page_index + 1,
                                    "table_index": tbl_idx,
                                    "headers": df.columns.tolist(),
                                    "data": df.values.tolist(),
                                    "markdown": df.to_markdown(index=False),
                                    "html": df.to_html(index=False),
                                })
                            except Exception:
                                pass
                except Exception:
                    pass

            # 检查是否提取到了文本
            first_page_text = doc[0].get_text() if doc else ""
            text_extracted = first_page_text.strip()

        doc.close()
    except Exception as e:
        logger.warning(f"PyMuPDF 表格提取失败: {e}")

    # 如果没有提取到表格或需要强制 OCR，且 OCR 服务可用
    need_ocr = (use_ocr is True) or (not tables and not text_extracted and use_ocr is not False)
    if need_ocr and ocr_service.available:
        logger.info(f"  [OCR] 对 {req.filename} 使用 DeepSeek-OCR 提取表格...")
        try:
            ocr_result = ocr_service.extract_pdf_with_ocr(path, max_pages)
            used_ocr = True
            page_count = ocr_result.get("page_count", page_count)

            for page in ocr_result.get("pages", []):
                page_tables = page.get("tables", [])
                for idx, table in enumerate(page_tables):
                    if table:
                        tables.append({
                            "page": page["page_num"],
                            "table_index": idx,
                            "headers": table[0] if table else [],
                            "data": table[1:] if len(table) > 1 else [],
                            "markdown": "\n".join(["|".join(row) for row in table]),
                        })
        except Exception as e:
            logger.warning(f"OCR 表格提取失败: {e}")

    return {
        "success": True,
        "filename": req.filename,
        "page_count": page_count,
        "pages_read": min(max_pages, page_count),
        "table_count": len(tables),
        "used_ocr": used_ocr,
        "tables": tables,
        "message": f"成功提取 {len(tables)} 个表格" if tables else "未检测到表格",
    }


# ──────────── 线上文件搜索 ────────────

class SearchFileRequest(BaseModel):
    query: str
    file_type: Optional[str] = None  # pdf/csv/excel/json/None
    max_results: Optional[int] = 5


class DownloadFileRequest(BaseModel):
    url: str


@router.post("/search-files")
def search_online_files(
    req: SearchFileRequest,
    current_user: User = Depends(get_user_from_token),
):
    """搜索线上可分析的文件"""
    try:
        searcher = get_web_file_searcher()
        files = searcher.search_files(
            query=req.query,
            file_type=req.file_type,
            max_results=req.max_results or 5
        )
        return {
            "success": True,
            "query": req.query,
            "count": len(files),
            "files": files
        }
    except Exception as e:
        logger.error(f"线上搜索失败: {e}")
        raise HTTPException(status_code=500, detail=f"搜索失败: {str(e)}")


@router.post("/download-file")
def download_online_file(
    req: DownloadFileRequest,
    current_user: User = Depends(get_user_from_token),
):
    """下载线上文件到用户工作区"""
    try:
        searcher = get_web_file_searcher()
        upload_dir = get_user_upload_dir(current_user.id)
        filename = searcher.download_file(req.url, upload_dir)

        if filename:
            return {
                "success": True,
                "filename": filename,
                "message": "下载成功"
            }
        else:
            raise HTTPException(status_code=400, detail="文件下载失败")
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"文件下载失败: {e}")
        raise HTTPException(status_code=500, detail=f"下载失败: {str(e)}")


@router.post("/search-and-download")
def search_and_download(
    req: SearchFileRequest,
    current_user: User = Depends(get_user_from_token),
):
    """搜索并自动下载最相关的文件"""
    try:
        searcher = get_web_file_searcher()
        upload_dir = get_user_upload_dir(current_user.id)

        files = searcher.search_files(
            query=req.query,
            file_type=req.file_type,
            max_results=(req.max_results or 5) * 2
        )

        if not files:
            return {
                "success": False,
                "query": req.query,
                "message": "未找到可下载的文件"
            }

        # 下载前 3 个最相关的文件
        downloaded = []
        for file_info in files[:3]:
            filename = searcher.download_file(file_info['url'], upload_dir)
            if filename:
                downloaded.append({
                    "title": file_info['title'],
                    "filename": filename,
                    "url": file_info['url'],
                    "file_type": file_info['file_type']
                })

        return {
            "success": True,
            "query": req.query,
            "downloaded_count": len(downloaded),
            "total_found": len(files),
            "files": downloaded,
            "message": f"成功下载 {len(downloaded)} 个文件" if downloaded else "文件下载失败"
        }
    except Exception as e:
        logger.error(f"搜索下载失败: {e}")
        raise HTTPException(status_code=500, detail=f"操作失败: {str(e)}")


# ──────────── Cleanup ────────────

@router.post("/cleanup")
def cleanup_user_data(current_user: User = Depends(get_user_from_token)):
    """主动清理当前用户的所有数据（前端在用户登出时调用）"""
    clean_user_data(current_user.id)
    return {"message": "用户数据已清理"}
