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
import uuid
import logging
import asyncio
from typing import Optional
from fastapi import APIRouter, HTTPException, UploadFile, File, Depends
from fastapi.responses import JSONResponse, StreamingResponse, FileResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from database import get_db
from models.user import User
from routers.auth import get_user_from_token
from services.code_sandbox import (
    execute_code,
    get_user_upload_dir,
    get_user_generated_dir,
    clean_user_data,
)
from agents.llm_setup import get_llm

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/omni", tags=["OmniData"])

# ──────────── Schemas ────────────

class ExecuteRequest(BaseModel):
    code: str
    timeout: Optional[int] = 60

class AnalyzeRequest(BaseModel):
    query: str
    files: list[str] = []

# ──────────── File Management ────────────

ALLOWED_EXTENSIONS = {".csv", ".xlsx", ".xls", ".sqlite", ".db"}

@router.post("/upload")
async def upload_file(
    file: UploadFile = File(...),
    current_user: User = Depends(get_user_from_token),
):
    """上传文件到当前用户的工作区"""
    ext = os.path.splitext(file.filename or "data.csv")[1].lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(status_code=400, detail=f"不支持的文件格式: {ext}，支持 {ALLOWED_EXTENSIONS}")

    save_name = file.filename or f"data{ext}"
    upload_dir = get_user_upload_dir(current_user.id)
    save_path = os.path.join(upload_dir, save_name)
    if os.path.exists(save_path):
        name_stem = os.path.splitext(save_name)[0]
        save_name = f"{name_stem}_{uuid.uuid4().hex[:4]}{ext}"
        save_path = os.path.join(upload_dir, save_name)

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
    safe_path = os.path.normpath(os.path.join(upload_dir, filename))
    if not safe_path.startswith(upload_dir):
        raise HTTPException(status_code=400, detail="非法路径")
    if not os.path.exists(safe_path):
        raise HTTPException(status_code=404, detail="文件不存在")
    os.remove(safe_path)
    return {"message": "删除成功"}


@router.get("/preview/{filename:path}")
def preview_file(
    filename: str,
    current_user: User = Depends(get_user_from_token),
):
    """预览文件内容，支持上传文件（CSV/XLSX/SQLite/DB）和生成文件（PNG/CSV）"""
    # 先查当前用户的上传目录
    upload_dir = get_user_upload_dir(current_user.id)
    fpath = os.path.normpath(os.path.join(upload_dir, filename))
    if not fpath.startswith(upload_dir) or not os.path.exists(fpath):
        # 再查当前用户的生成目录
        gen_dir = get_user_generated_dir(current_user.id)
        fpath = os.path.normpath(os.path.join(gen_dir, filename))
        if not fpath.startswith(gen_dir) or not os.path.exists(fpath):
            raise HTTPException(status_code=404, detail="文件不存在")

    ext = os.path.splitext(filename)[1].lower()
    if ext == ".png":
        download_url = f"/api/omni/generated/{filename}"
        return {
            "columns": [], "rows": [], "shape": None, "dtypes": {},
            "imageUrl": download_url,
            "message": "生成的图表"
        }
    try:
        if ext == ".csv":
            import pandas as pd
            df = pd.read_csv(fpath, nrows=200)
        elif ext in (".xlsx", ".xls"):
            import pandas as pd
            df = pd.read_excel(fpath, nrows=200)
        elif ext in (".sqlite", ".db"):
            import sqlite3
            conn = sqlite3.connect(fpath)
            tables = pd.read_sql("SELECT name FROM sqlite_master WHERE type='table'", conn)
            if tables.empty:
                return {"columns": [], "rows": [], "message": "数据库中没有表"}
            first_table = tables.iloc[0]["name"]
            df = pd.read_sql(f"SELECT * FROM \"{first_table}\" LIMIT 200", conn)
            conn.close()
        else:
            return {"columns": [], "rows": [], "message": f"不支持预览 {ext} 文件"}
        return {
            "columns": list(df.columns),
            "rows": df.to_dict(orient="records"),
            "shape": list(df.shape),
            "dtypes": {col: str(dtype) for col, dtype in df.dtypes.items()},
            "message": f"前 {len(df)} 行（共 {df.shape[0]} 行）" if len(df) < 200 else f"前 200 行（共 {df.shape[0]} 行，完整数据请下载）",
        }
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
        generated_dir = get_user_generated_dir(user_id)

        # Stage 0: File context
        file_contexts = []
        for fn in req.files:
            fpath = os.path.normpath(os.path.join(upload_dir, fn))
            if fpath.startswith(upload_dir) and os.path.exists(fpath):
                import pandas as pd
                try:
                    df = pd.read_csv(fpath, nrows=5)
                    info = f"文件: {fn}\n列: {list(df.columns)}\n前5行:\n{df.to_string()}"
                    file_contexts.append(info)
                except Exception:
                    file_contexts.append(f"文件: {fn}（无法读取）")
        file_block = "\n\n---\n\n".join(file_contexts) if file_contexts else "无已上传文件"

        # ── Stage 1: Understand & Generate Code ──
        yield _sse_message({"type": "status", "stage": "understand", "message": "📖 正在理解数据并生成分析代码..."})

        schema_details = []
        for fn in req.files:
            fpath_s = os.path.normpath(os.path.join(upload_dir, fn))
            if os.path.exists(fpath_s):
                schema_details.append(f"- '{fn}' → 读取: pd.read_csv(os.path.join(UPLOAD_DIR, '{fn}'))")

        schema_block = "\n".join(schema_details) if schema_details else "# 无文件数据"

        code_gen_prompt = f"""你是一个精通 Python 数据分析的数据科学家。

## 模式识别
检查用户的问题或问题开头是否包含以下标记：
- 如果包含 "[模式：整合修改表格]" 或用户要求"整合"、"合并"、"生成新表"、"修改"等，则进入"**表格处理模式**"：
  * 您的任务是整合/修改用户的表格数据，生成一个新的表格
  * 必须使用 df.to_csv(os.path.join(GENERATED_DIR, "result.csv"), index=False) 保存结果
  * 在文本中提及："✅ 我已生成了新的表格文件 result.csv，您可以在左侧列表中查看并下载。"
- 否则进入"**分析模式**"（默认）：按照标准数据分析流程给出洞察

## 标准分析模式输出结构
## 数据分析结果与业务洞察
### 1. 数据概览
### 2. 核心维度分析
### 3. [其他维度分析]
### 4. [其他维度分析]
### 5. 业务洞察

!! 非常重要：回答的内容中绝对不要展示任何 Python 代码。请将 Python 代码放在回答的最后，且必须放在单独的 <python_code_block> 标签内。 !!

数据文件:
{file_block}

用户问题: {req.query}

数据文件路径:
{schema_block}

**重要环境说明：**
执行环境中已预定义以下变量：
  - `UPLOAD_DIR` — 数据文件所在目录
  - `GENERATED_DIR` — 输出文件保存目录
  - `plt` — matplotlib.pyplot 已导入并配置好 Agg 后端

**规则：**
1. 读取数据：使用 os.path.join(UPLOAD_DIR, "文件名.csv")
2. 保存图表：用 plt.savefig(os.path.join(GENERATED_DIR, "chart.png"))
3. 保存 CSV：用 df.to_csv(os.path.join(GENERATED_DIR, "result.csv"), index=False)
4. 禁止使用硬编码的绝对路径

**数据清洗规则：**
5. 读取数据后必须先处理缺失值（NaN）
6. 用于图表的分类列必须 dropna() 或 fillna()
7. 数值列如有必要做异常值过滤

**图表展示规则：**
8. 图表只展示最重要的数据子集（Top 10、Top 15）
9. 柱状图/折线图：分类超过 12 个只展示 Top 10 + "其他"
10. 饼图：分块超过 8 个将小份额合并为"其他"
11. 在文本分析中可以完整描述所有数据，但图表必须精简

请按照上述结构严格执行输出。"""

        collected = ""
        try:
            for chunk in llm.stream([{"role": "system", "content": "你是专业的数据科学顾问与 Python 工程师。"}, {"role": "user", "content": code_gen_prompt}]):
                text = getattr(chunk, 'content', str(chunk))
                if text:
                    collected += text
                    yield _sse_message({"type": "token", "text": text})
        except (AttributeError, TypeError):
            resp = llm.invoke([{"role": "system", "content": "你是专业的数据科学顾问与 Python 工程师。"}, {"role": "user", "content": code_gen_prompt}])
            collected = resp.content if hasattr(resp, 'content') else str(resp)
            yield _sse_message({"type": "token", "text": collected})

        import re
        code_blocks = re.findall(r"<python_code_block>\n?(.*?)</python_code_block>", collected, re.DOTALL)
        code_to_execute = code_blocks[0] if code_blocks else ""
        display_content = re.sub(r"<python_code_block>.*?</python_code_block>", "", collected, flags=re.DOTALL).strip()
        yield _sse_message({"type": "stage", "stage": "understand", "content": display_content, "executable_code": code_to_execute})

        # ── Stage 2: Execute ──
        yield _sse_message({"type": "status", "stage": "execute", "message": "⚡ 正在执行分析代码..."})

        exec_result = execute_code(code_to_execute, user_id=user_id)

        yield _sse_message({
            "type": "stage",
            "stage": "execute",
            "stdout": exec_result.get("stdout", ""),
            "stderr": exec_result.get("stderr", ""),
            "success": exec_result.get("success", False),
            "plots": exec_result.get("plots", []),
            "generated_files": exec_result.get("generated_files", []),
        })

        # ── Stage 3: Report ──
        if exec_result.get("success"):
            yield _sse_message({"type": "status", "stage": "report", "message": "📊 正在生成分析报告..."})
        else:
            yield _sse_message({"type": "status", "stage": "report", "message": "⚠️ 代码执行出错，正在生成错误报告..."})

        try:
            exec_stdout = exec_result.get("stdout", "")
            exec_stderr = exec_result.get("stderr", "")
            report_prompt = f"""请根据以下数据分析执行结果生成一份简洁的分析报告：

执行结果：
{exec_stdout[:2000] if exec_stdout else "（无输出）"}
{'执行错误：' + exec_stderr[:1000] if exec_stderr else ''}

请用中文总结分析发现，以 Markdown 格式输出。"""
            report_resp = llm.invoke([{"role": "system", "content": "你是专业的数据分析师。"}, {"role": "user", "content": report_prompt}])
            report_text = report_resp.content if hasattr(report_resp, 'content') else str(report_resp)
            yield _sse_message({"type": "token", "text": "\n\n---\n\n### 📋 分析报告\n\n" + report_text})
        except Exception:
            yield _sse_message({"type": "token", "text": "\n\n---\n\n分析执行完成。"})

        yield _sse_message({"type": "stage", "stage": "report", "content": "报告生成完成"})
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
    safe_path = os.path.normpath(os.path.join(gen_dir, filename))
    if not safe_path.startswith(gen_dir):
        raise HTTPException(status_code=400, detail="非法路径")
    if not os.path.exists(safe_path):
        raise HTTPException(status_code=404, detail="文件不存在")
    return FileResponse(safe_path, filename=filename)


# ──────────── Cleanup ────────────

@router.post("/cleanup")
def cleanup_user_data(current_user: User = Depends(get_user_from_token)):
    """主动清理当前用户的所有数据（前端在用户登出时调用）"""
    clean_user_data(current_user.id)
    return {"message": "用户数据已清理"}
