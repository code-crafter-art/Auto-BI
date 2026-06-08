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
import json
import math
import uuid
import logging
import re
from datetime import date, datetime
from decimal import Decimal
from typing import Optional
from fastapi import APIRouter, HTTPException, UploadFile, File, Depends
from fastapi.responses import StreamingResponse, FileResponse
from pydantic import BaseModel

from models.user import User
from routers.auth import get_user_from_token
from services.code_sandbox import (
    execute_code,
    get_user_upload_dir,
    get_user_generated_dir,
    clean_user_data,
)
from agents.llm_setup import get_llm
from services.rag_service import rag_service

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

# ──────────── File Management ────────────

ALLOWED_EXTENSIONS = {".csv", ".xlsx", ".xls", ".sqlite", ".db", ".json"}
SAFE_FILENAME_RE = re.compile(r"[^\w.()\-一-鿿 ]+", re.UNICODE)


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


def _read_json_dataframe(path: str):
    import pandas as pd
    try:
        return pd.read_json(path, lines=True).head(200)
    except ValueError:
        return pd.read_json(path).head(200)


def _preview_dataframe(df):
    rows = _rows_to_json_safe(df.to_dict(orient="records"))
    return {
        "columns": [str(col) for col in df.columns],
        "rows": rows,
        "shape": list(df.shape),
        "dtypes": {str(col): str(dtype) for col, dtype in df.dtypes.items()},
        "message": f"前 {len(df)} 行" if len(df) < 200 else "前 200 行（完整数据请下载）",
    }


def _describe_file_context(upload_dir: str, filename: str) -> str:
    """Build a compact schema/sample block for CSV, Excel, JSON and SQLite files."""
    fpath = _resolve_under(upload_dir, filename)
    if not os.path.exists(fpath):
        return f"文件: {filename}（不存在或已过期）"

    ext = os.path.splitext(filename)[1].lower()
    try:
        import pandas as pd
        if ext == ".csv":
            df = pd.read_csv(fpath, nrows=5)
            return f"文件: {filename}\n类型: CSV\n列: {list(df.columns)}\n前5行:\n{df.to_string()}"
        if ext in (".xlsx", ".xls"):
            df = pd.read_excel(fpath, nrows=5)
            return f"文件: {filename}\n类型: Excel\n列: {list(df.columns)}\n前5行:\n{df.to_string()}"
        if ext == ".json":
            df = _read_json_dataframe(fpath).head(5)
            return f"文件: {filename}\n类型: JSON\n列: {list(df.columns)}\n前5行:\n{df.to_string()}"
        if ext in (".sqlite", ".db"):
            import sqlite3
            conn = sqlite3.connect(fpath)
            try:
                tables = pd.read_sql("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name", conn)
                if tables.empty:
                    return f"文件: {filename}\n类型: SQLite\n数据库中没有表"
                parts = [f"文件: {filename}", "类型: SQLite", f"表: {tables['name'].tolist()}"]
                for table in tables["name"].tolist()[:3]:
                    df = pd.read_sql(f'SELECT * FROM "{table}" LIMIT 5', conn)
                    parts.append(f"表 {table} 列: {list(df.columns)}\n前5行:\n{df.to_string()}")
                return "\n".join(parts)
            finally:
                conn.close()
    except Exception as exc:
        return f"文件: {filename}（读取失败: {exc}）"

    return f"文件: {filename}（暂不支持读取 {ext} 上下文）"


def _schema_instruction(upload_dir: str, filename: str) -> str:
    fpath = _resolve_under(upload_dir, filename)
    if not os.path.exists(fpath):
        return f"- '{filename}' → 文件不存在或已过期"
    ext = os.path.splitext(filename)[1].lower()
    if ext in (".csv", ".xlsx", ".xls", ".json"):
        return f"- '{filename}' → 推荐读取: df = load_data('{filename}')"
    if ext in (".sqlite", ".db"):
        return f"- '{filename}' → 推荐读取: tables = list_sqlite_tables('{filename}'); df = load_data('{filename}', table=tables[0])"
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

    content = await file.read()
    with open(save_path, "wb") as f:
        f.write(content)
    logger.info(f"  [Omni] 用户 {current_user.id} 上传: {save_name} ({len(content)/1024/1024:.1f}MB)")
    return {"message": "上传成功", "filename": save_name}


@router.get("/files")
def list_files(current_user: User = Depends(get_user_from_token)):
    """列出当前用户已上传的文件"""
    upload_dir = get_user_upload_dir(current_user.id)
    files = []
    for f in sorted(os.listdir(upload_dir)):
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
    return {"message": "删除成功"}


@router.get("/preview/{filename:path}")
def preview_file(
    filename: str,
    current_user: User = Depends(get_user_from_token),
):
    """预览文件内容，支持上传文件（CSV/XLSX/SQLite/DB/JSON）和生成文件（PNG/CSV/JSON）"""
    upload_dir = get_user_upload_dir(current_user.id)
    fpath = _resolve_under(upload_dir, filename)
    if not os.path.exists(fpath):
        gen_dir = get_user_generated_dir(current_user.id)
        fpath = _resolve_under(gen_dir, filename)
        if not os.path.exists(fpath):
            raise HTTPException(status_code=404, detail="文件不存在")

    ext = os.path.splitext(filename)[1].lower()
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


@router.post("/execute")
async def execute_code_endpoint(
    req: ExecuteRequest,
    current_user: User = Depends(get_user_from_token),
):
    """在当前用户环境中执行 Python 代码"""
    result = execute_code(req.code, user_id=current_user.id, timeout=req.timeout or 60)
    return result


# ──────────── SSE Analyze Stream ────────────

def _sse_message(data: dict) -> str:
    return f"data: {json.dumps(data, ensure_ascii=False)}\n\n"


async def analyze_stream_generator(req: AnalyzeRequest, user_id: int):
    """Agent 流式分析：Understand → Execute → Report（用户隔离）"""
    try:
        llm = get_llm()
        upload_dir = get_user_upload_dir(user_id)
        get_user_generated_dir(user_id)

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

        # Stage 0: File context
        file_contexts = [_describe_file_context(upload_dir, fn) for fn in selected_files]
        file_block = "\n\n---\n\n".join(file_contexts) if file_contexts else "本次任务未选择文件。"

        # ── Stage 1: Understand & Generate Code ──
        yield _sse_message({"type": "status", "stage": "understand", "message": "📖 正在理解数据并生成分析代码..."})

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
        try:
            rag_results = rag_service.query_with_expansion(req.query, n_results=4)
            rag_context = rag_service.format_results(rag_results, title="【可参考的业务指标/分析方法知识库】")
        except Exception as rag_exc:
            logger.warning(f"OmniData RAG 检索失败（非致命）: {rag_exc}")
            rag_context = ""

        code_gen_prompt = f"""你是一个精通 Python 数据分析的数据科学家，正在驱动一个自动化数据工作台。

## 任务配置
{mode_instruction}
- 输出目标：{output_type} — {output_instruction}

## 数据文件上下文
{file_block}

## 用户问题
{req.query}

## 知识库检索上下文
{rag_context or '未命中额外知识库内容；请基于数据文件上下文完成分析。'}

## 数据读取方式
执行环境中已经预定义：
- `UPLOAD_DIR`：用户上传文件目录
- `GENERATED_DIR`：结果文件保存目录
- `plt`：已配置 Agg 后端和中文字体的 matplotlib.pyplot
- `load_data(filename, table=None, **kwargs)`：自动读取 CSV / Excel / JSON / SQLite 首张表或指定表
- `list_sqlite_tables(filename)`：列出 SQLite 数据库表名

推荐读取语句：
{schema_block}

## 强制规则
1. 只使用 `load_data()` 或 `os.path.join(UPLOAD_DIR, filename)` 读取文件；禁止硬编码绝对路径。
2. 所有产物必须保存到 `GENERATED_DIR`，例如 `plt.savefig(os.path.join(GENERATED_DIR, "chart.png"), dpi=150, bbox_inches="tight")` 或 `df.to_csv(os.path.join(GENERATED_DIR, "result.csv"), index=False)`。
3. 图表只展示最重要的数据子集：Top 10/Top 15；类别太多要合并为“其他”。
4. 读取数据后先处理缺失值、重复值、异常值和类型转换问题，避免绘图或聚合失败。
5. 如果输出目标是 chart/table/file，必须实际生成对应文件。
6. 回答内容中绝对不要展示任何 Python 代码；Python 代码必须放在最后单独的 `<python_code_block>` 标签内。
7. 代码必须完整可执行，包含必要 import，但不要覆盖 `UPLOAD_DIR`、`GENERATED_DIR`、`plt`、`load_data`。
8. 服务器资源有限（4核4G）：禁止 multiprocessing/joblib 并行、禁止网络请求、禁止递归/暴力嵌套循环处理大表。
9. 默认使用 `load_data("文件名", max_rows=100000)` 读取；如需精确聚合，优先用 groupby/向量化，避免把整表 print 出来。
10. 图表最多生成 3 张，figsize 不超过 (10, 6)，dpi 不超过 120；画图前必须先聚合/采样，严禁对几十万点直接散点绘图。
11. stdout 只输出关键摘要，不要 print(df) 或 print 大数组；结果明细应保存为 CSV。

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
        display_content = re.sub(r"<python_code_block>.*?</python_code_block>", "", collected, flags=re.DOTALL).strip()
        display_content = re.sub(r"```(?:python|py)?\n.*?```", "", display_content, flags=re.DOTALL | re.IGNORECASE).strip()
        # 代码生成阶段的自然语言初稿只用于技术详情和最终报告参考，不直接展示到对话正文，避免和最终报告重复。
        yield _sse_message({"type": "stage", "stage": "understand", "draft_content": display_content, "executable_code": code_to_execute})

        # ── Stage 2: Execute ──
        yield _sse_message({"type": "status", "stage": "execute", "message": "⚡ 正在执行分析代码..."})

        if code_to_execute:
            exec_result = execute_code(code_to_execute, user_id=user_id)
        else:
            exec_result = {"success": False, "stdout": "", "stderr": "模型没有生成可执行 Python 代码", "plots": [], "generated_files": []}

        # One-shot self-healing: if generated code fails, ask the LLM to repair and retry once.
        repaired = False
        if not exec_result.get("success") and code_to_execute:
            yield _sse_message({"type": "status", "stage": "execute", "message": "🛠️ 执行失败，正在尝试自动修复代码..."})
            repair_prompt = f"""下面的 Python 数据分析代码执行失败。请根据错误修复它，并只在 `<python_code_block>` 标签中返回完整可执行代码。

用户问题：{req.query}
任务模式：{mode}
输出目标：{output_type}
可用文件：{selected_files}
读取方式：
{schema_block}

原代码：
```python
{code_to_execute}
```

stdout:
{exec_result.get('stdout', '')[:2000]}

stderr:
{exec_result.get('stderr', '')[:3000]}

要求：保留原分析目标；禁止硬编码绝对路径；产物保存到 GENERATED_DIR；使用 load_data(..., max_rows=100000)；不要 print 大表；图表最多 3 张且先聚合/采样。"""
            try:
                repair_resp = llm.invoke([
                    {"role": "system", "content": "你是严谨的 Python 调试专家。"},
                    {"role": "user", "content": repair_prompt},
                ])
                repair_text = repair_resp.content if hasattr(repair_resp, 'content') else str(repair_resp)
                repaired_code = _extract_python_code(repair_text)
                if repaired_code and repaired_code.strip() != code_to_execute.strip():
                    code_to_execute = repaired_code
                    repaired = True
                    exec_result = execute_code(code_to_execute, user_id=user_id)
            except Exception as repair_exc:
                logger.warning(f"OmniData repair attempt failed: {repair_exc}")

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
        })

        # ── Stage 3: Report ──
        if exec_result.get("success"):
            yield _sse_message({"type": "status", "stage": "report", "message": "📊 正在生成分析报告..."})
        else:
            yield _sse_message({"type": "status", "stage": "report", "message": "⚠️ 代码执行出错，正在生成错误报告..."})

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
- 如果有生成文件，用列表说明文件名和用途。
- 如果失败，说明失败原因和用户可以怎么调整需求/数据。
- 不要展示 Python 代码，也不要展示 <python_code_block> 标签。
- 不要编造报告生成时间；如果需要写时间，只能写“报告生成日期：{today}”，否则不要写报告时间。"""
            report_resp = llm.invoke([
                {"role": "system", "content": "你是专业的数据分析师。"},
                {"role": "user", "content": report_prompt},
            ])
            report_text = report_resp.content if hasattr(report_resp, 'content') else str(report_resp)
            yield _sse_message({"type": "token", "text": "\n\n---\n\n### 📋 分析报告\n\n" + report_text})
        except Exception:
            yield _sse_message({"type": "token", "text": "\n\n---\n\n分析执行完成。"})

        yield _sse_message({"type": "stage", "stage": "report", "generated_files": exec_result.get("generated_files", [])})
        yield _sse_message({"type": "done"})

    except Exception as e:
        logger.error(f"OmniData stream error: {e}", exc_info=True)
        yield _sse_message({"type": "error", "message": str(e)})


@router.post("/analyze/stream")
async def analyze_stream(
    req: AnalyzeRequest,
    current_user: User = Depends(get_user_from_token),
):
    """Agent 端到端分析流（用户隔离）"""
    return StreamingResponse(
        analyze_stream_generator(req, user_id=current_user.id),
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


# ──────────── Cleanup ────────────

@router.post("/cleanup")
def cleanup_user_data(current_user: User = Depends(get_user_from_token)):
    """主动清理当前用户的所有数据（前端在用户登出时调用）"""
    clean_user_data(current_user.id)
    return {"message": "用户数据已清理"}
