"""
Python code execution sandbox using subprocess.
Executes generated analysis code with bounded CPU, memory, stdout and plot output.
Files are stored in per-user temp cache dirs and auto-cleaned after inactivity.
"""
import base64
import json
import logging
import os
import re
import subprocess
import sys
import tempfile
import threading
import time
from typing import Optional

logger = logging.getLogger(__name__)

# Base cache directory
CACHE_DIR = os.path.join(tempfile.gettempdir(), "auto-bi-omni-cache")
EXECUTION_TIMEOUT = int(os.getenv("OMNI_EXECUTION_TIMEOUT", "75"))
USER_TTL = int(os.getenv("OMNI_USER_TTL", "1800"))  # 30 minutes by default
MAX_INPUT_ROWS = int(os.getenv("OMNI_MAX_INPUT_ROWS", "100000"))
MAX_EXCEL_ROWS = int(os.getenv("OMNI_MAX_EXCEL_ROWS", "50000"))
PDF_MAX_PAGES = int(os.getenv("OMNI_PDF_MAX_PAGES", "30"))
PDF_MAX_CHARS = None  # No character limit
MAX_STDOUT_CHARS = int(os.getenv("OMNI_MAX_STDOUT_CHARS", "20000"))
MAX_STDERR_CHARS = int(os.getenv("OMNI_MAX_STDERR_CHARS", "12000"))
MAX_PLOTS = int(os.getenv("OMNI_MAX_PLOTS", "3"))
MAX_PLOT_BYTES = int(os.getenv("OMNI_MAX_PLOT_BYTES", str(3 * 1024 * 1024)))
MAX_GENERATED_FILE_BYTES = int(os.getenv("OMNI_MAX_GENERATED_FILE_BYTES", str(30 * 1024 * 1024)))
# Keep the child comfortably below 4GB so the API/frontend still have RAM.
SANDBOX_MEMORY_MB = int(os.getenv("OMNI_SANDBOX_MEMORY_MB", "1536"))
os.makedirs(CACHE_DIR, exist_ok=True)

SAMPLE_EXTENSIONS = (".csv", ".xlsx", ".xls", ".sqlite", ".db", ".json")
def _sync_bundled_samples(upload_dir: str):
    """Keep the lightweight bundled demo sample available without touching user uploads."""
    try:
        import shutil
        data_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "data")
        if not os.path.exists(data_dir):
            return 0

        copied = 0
        for filename in sorted(os.listdir(data_dir)):
            src = os.path.join(data_dir, filename)
            dst = os.path.join(upload_dir, filename)
            if os.path.isfile(src) and filename.endswith(SAMPLE_EXTENSIONS) and not os.path.exists(dst):
                shutil.copy2(src, dst)
                copied += 1
        return copied
    except Exception as e:
        logger.warning(f"  [Samples] Failed to sync bundled samples: {e}")
        return 0


def get_user_upload_dir(user_id: int) -> str:
    """Get the upload directory for a specific user and keep bundled demo samples in sync."""
    d = os.path.join(CACHE_DIR, "uploaded", f"user_{user_id}")
    os.makedirs(d, exist_ok=True)
    loaded = _sync_bundled_samples(d)
    if loaded:
        logger.info(f"  [User {user_id}] Loaded {loaded} bundled demo sample file(s)")
    os.utime(d, None)
    return d


def get_user_generated_dir(user_id: int) -> str:
    """Get the generated files directory for a specific user. Created on first access."""
    d = os.path.join(CACHE_DIR, "generated", f"user_{user_id}")
    os.makedirs(d, exist_ok=True)
    os.utime(d, None)
    return d


def _dir_age(path: str) -> float:
    """Directory age in seconds based on mtime."""
    if not os.path.exists(path):
        return 0
    return time.time() - os.path.getmtime(path)


def clean_user_data(user_id: int):
    """Remove all files for a specific user (called on logout)."""
    for base_dir in [os.path.join(CACHE_DIR, "uploaded"), os.path.join(CACHE_DIR, "generated")]:
        user_dir = os.path.join(base_dir, f"user_{user_id}")
        if os.path.exists(user_dir):
            import shutil
            try:
                shutil.rmtree(user_dir)
                logger.info(f"  [Cleanup] Removed all data for user_{user_id}")
            except Exception as e:
                logger.warning(f"  [Cleanup] Failed to remove user_{user_id}: {e}")


def clean_expired_user_dirs(ttl: int = USER_TTL):
    """Remove user directories that have not been accessed in ttl seconds."""
    removed = 0
    for base_dir in [os.path.join(CACHE_DIR, "uploaded"), os.path.join(CACHE_DIR, "generated")]:
        if not os.path.isdir(base_dir):
            continue
        for dirname in os.listdir(base_dir):
            dirpath = os.path.join(base_dir, dirname)
            if not os.path.isdir(dirpath) or not dirname.startswith("user_"):
                continue
            if _dir_age(dirpath) > ttl:
                import shutil
                try:
                    shutil.rmtree(dirpath)
                    removed += 1
                    logger.debug(f"  [Cache] Removed expired user dir: {dirname}")
                except OSError:
                    pass
    if removed:
        logger.info(f"  [Cache] Cleaned {removed} expired user dir(s)")


def start_cleanup_thread(interval: float = 120.0):
    """Start a daemon thread that periodically removes expired user data."""
    def _loop():
        while True:
            time.sleep(interval)
            try:
                clean_expired_user_dirs()
            except Exception as e:
                logger.warning(f"  [Cache] Cleanup error: {e}")

    thread = threading.Thread(target=_loop, daemon=True)
    thread.start()
    logger.info(f"  [Cache] Cleanup thread started (interval={interval}s, ttl={USER_TTL}s)")


def _truncate(text: Optional[str], limit: int) -> str:
    text = text or ""
    if len(text) <= limit:
        return text
    return text[:limit] + f"\n...（输出过长，已截断到 {limit} 字符）"


def _sandbox_preexec(timeout: int):
    """Set POSIX resource limits in the child process when available."""
    def _apply_limits():
        try:
            import resource
            memory_bytes = SANDBOX_MEMORY_MB * 1024 * 1024
            resource.setrlimit(resource.RLIMIT_AS, (memory_bytes, memory_bytes))
            resource.setrlimit(resource.RLIMIT_CPU, (max(10, timeout + 5), max(15, timeout + 10)))
            resource.setrlimit(resource.RLIMIT_FSIZE, (MAX_GENERATED_FILE_BYTES, MAX_GENERATED_FILE_BYTES))
        except Exception:
            pass
    return _apply_limits if os.name == "posix" else None


def _safe_env() -> dict:
    """Return a minimal child environment without deployment secrets."""
    env = {
        "PYTHONIOENCODING": "utf-8",
        "MPLBACKEND": "Agg",
    }
    # Scientific Python libraries can spawn many threads by default. On 4C/4G this hurts responsiveness.
    for key in [
        "OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS",
        "VECLIB_MAXIMUM_THREADS", "BLIS_NUM_THREADS",
    ]:
        env[key] = "1"
    return env


def execute_code(code: str, user_id: int, timeout: int = EXECUTION_TIMEOUT) -> dict:
    """
    Execute Python code in a bounded subprocess with per-user paths.

    Returns:
        {
            "success": bool,
            "stdout": str,
            "stderr": str,
            "plots": [str],
            "generated_files": [str],
        }
    """
    timeout = max(5, min(int(timeout or EXECUTION_TIMEOUT), EXECUTION_TIMEOUT))
    upload_dir = get_user_upload_dir(user_id)
    generated_dir = get_user_generated_dir(user_id)
    os.makedirs(generated_dir, exist_ok=True)

    prologue = f'''
import os, sys, json, base64, builtins
GENERATED_DIR = {generated_dir!r}
UPLOAD_DIR = {upload_dir!r}
os.environ["TMPDIR"] = GENERATED_DIR
os.environ["TEMP"] = GENERATED_DIR
os.environ["TMP"] = GENERATED_DIR
MAX_INPUT_ROWS = {MAX_INPUT_ROWS!r}
MAX_EXCEL_ROWS = {MAX_EXCEL_ROWS!r}
PDF_MAX_PAGES = {PDF_MAX_PAGES!r}
PDF_MAX_CHARS = {PDF_MAX_CHARS!r}
PDF_MAX_CHARS = 10 * 1000 * 1000 if PDF_MAX_CHARS is None else PDF_MAX_CHARS
MAX_STDOUT_CHARS = {MAX_STDOUT_CHARS!r}
MAX_PLOTS = {MAX_PLOTS!r}
MAX_PLOT_BYTES = {MAX_PLOT_BYTES!r}
MAX_GENERATED_FILE_BYTES = {MAX_GENERATED_FILE_BYTES!r}
os.makedirs(GENERATED_DIR, exist_ok=True)
_initial_generated_state = {{}}
for _name in os.listdir(GENERATED_DIR):
    _path = os.path.join(GENERATED_DIR, _name)
    if os.path.isfile(_path):
        try:
            _initial_generated_state[_name] = (os.path.getmtime(_path), os.path.getsize(_path))
        except OSError:
            pass

_printed_chars = 0
_original_print = builtins.print
def _bounded_print(*args, **kwargs):
    global _printed_chars
    text = " ".join(str(a) for a in args)
    remaining = MAX_STDOUT_CHARS - _printed_chars
    if remaining <= 0:
        return
    if len(text) > remaining:
        text = text[:remaining] + "\\n...（print 输出过长，已截断）"
    _printed_chars += len(text) + 1
    _original_print(text, **{{k: v for k, v in kwargs.items() if k in ("sep", "end", "file", "flush")}})
builtins.print = _bounded_print

def _safe_upload_path(filename):
    path = os.path.abspath(os.path.normpath(os.path.join(UPLOAD_DIR, filename)))
    if os.path.commonpath([os.path.abspath(UPLOAD_DIR), path]) != os.path.abspath(UPLOAD_DIR):
        raise ValueError("非法文件路径")
    return path

def list_sqlite_tables(filename):
    import sqlite3, pandas as pd
    path = _safe_upload_path(filename)
    with sqlite3.connect(path) as conn:
        tables = pd.read_sql("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name", conn)
    return tables["name"].tolist()

def _notice_truncated(filename, max_rows):
    if max_rows:
        _original_print(f"[OmniData] {{filename}} 为控制内存最多读取 {{max_rows}} 行；如需全量精确计算请缩小文件或分批聚合。")

def _bounded_max_rows(value, ext):
    try:
        bounded = int(value or MAX_INPUT_ROWS)
    except (TypeError, ValueError):
        bounded = MAX_INPUT_ROWS
    if bounded <= 0:
        bounded = MAX_INPUT_ROWS
    bounded = min(bounded, MAX_INPUT_ROWS)
    if ext in (".xlsx", ".xls"):
        bounded = min(bounded, MAX_EXCEL_ROWS)
    return bounded

def _clean_pdf_metadata(metadata):
    result = {{}}
    if not metadata:
        return result
    for key, value in dict(metadata).items():
        if value is None:
            continue
        result[str(key).lstrip("/")] = str(value)
    return result

def _normalize_pdf_text(text):
    import re
    text = (text or "").replace("\\x00", "")
    # Normalize encoding to handle special characters
    text = text.encode("utf-8", errors="replace").decode("utf-8")
    text = re.sub(r"[ \\t]+", " ", text)
    text = re.sub(r"\\n{{3,}}", "\\n\\n", text)
    return text.strip()

def _extract_pdf_with_pymupdf(path, max_pages, max_chars):
    import fitz
    doc = fitz.open(path)
    try:
        if doc.needs_pass and not doc.authenticate(""):
            raise ValueError("PDF 已加密，无法读取文本")
        page_count = doc.page_count
        pages_to_read = min(max_pages, page_count)
        page_texts = []
        pages_read = 0
        total_chars = 0
        truncated = page_count > max_pages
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
        return {{
            "text": "\\n\\n".join(page_texts),
            "page_count": page_count,
            "pages_read": pages_read,
            "metadata": doc.metadata or {{}},
            "truncated": truncated,
        }}
    finally:
        doc.close()

def _extract_pdf_with_pypdf(path, max_pages, max_chars):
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
    pages_read = 0
    total_chars = 0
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
    return {{
        "text": "\\n\\n".join(page_texts),
        "page_count": page_count,
        "pages_read": pages_read,
        "metadata": _clean_pdf_metadata(reader.metadata),
        "truncated": truncated,
    }}

def load_pdf(filename, max_pages=PDF_MAX_PAGES, max_chars=PDF_MAX_CHARS, extract_tables=True):
    path = _safe_upload_path(filename)
    if os.path.splitext(filename)[1].lower() != ".pdf":
        raise ValueError("load_pdf 只支持 .pdf 文件")
    try:
        max_pages = max(1, int(max_pages or PDF_MAX_PAGES))
    except (TypeError, ValueError):
        max_pages = PDF_MAX_PAGES
    try:
        if max_chars is None:
            max_chars = 10 * 1000 * 1000  # 10 million chars (practical limit
        else:
            max_chars = max(1000, int(max_chars))
    except (TypeError, ValueError):
        max_chars = 10 * 1000 * 1000

    try:
        extracted = _extract_pdf_with_pymupdf(path, max_pages, max_chars)
    except ImportError:
        extracted = _extract_pdf_with_pypdf(path, max_pages, max_chars)

    text = extracted.get("text") or ""
    tables = []

    # 提取表格（文本型 PDF）
    if extract_tables:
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
                                tables.append({{
                                    "page": page_index + 1,
                                    "table_index": tbl_idx,
                                    "headers": df.columns.tolist(),
                                    "data": df.values.tolist(),
                                    "markdown": df.to_markdown(index=False),
                                }})
                            except Exception:
                                pass
                except Exception:
                    pass
            doc.close()
        except Exception:
            pass

    if not text.strip():
        _original_print(f"[OmniData] {{filename}} 未提取到文本；可能是扫描件或图片型 PDF，如需 OCR 请使用 DeepSeek-OCR API。")
    elif extracted.get("truncated"):
        _original_print(f"[OmniData] {{filename}} 为控制资源最多读取前 {{max_pages}} 页、{{len(text)}} 字符。")

    result = {{
        "filename": filename,
        "page_count": extracted.get("page_count", 0),
        "pages_read": extracted.get("pages_read", 0),
        "text": text,
        "metadata": _clean_pdf_metadata(extracted.get("metadata")),
        "truncated": bool(extracted.get("truncated")),
        "tables": tables,
        "table_count": len(tables),
    }}

    if tables:
        _original_print(f"[OmniData] {{filename}} 检测到 {{len(tables)}} 个表格。")

    return result

def extract_table_to_csv(filename, page_num=None, table_index=0, output_name=None):
    import pandas as pd

    doc = load_pdf(filename)
    tables = doc.get('tables', [])

    if not tables:
        _original_print("[OmniData] 未检测到任何表格")
        return None

    # 筛选页码
    if page_num is not None:
        page_tables = [t for t in tables if t['page'] == page_num]
        if not page_tables:
            all_pages = sorted(set(t['page'] for t in tables))
            page_info = ", ".join([str(p) for p in all_pages])
            _original_print("[OmniData] 第 " + str(page_num) + " 页没有表格，有表格的页码: " + page_info)
            return None
        tables = page_tables

    # 选择表格
    if table_index >= len(tables):
        _original_print("[OmniData] 表格索引超出范围，该页只有 " + str(len(tables)) + " 个表格")
        return None

    tbl = tables[table_index]
    df = pd.DataFrame(tbl['data'], columns=tbl['headers'])

    # 生成输出文件名
    if output_name is None:
        base_name = os.path.splitext(filename)[0]
        page_suffix = "_page" + str(tbl['page']) if page_num else ""
        idx_suffix = "_tbl" + str(table_index) if page_num else ""
        output_name = base_name + page_suffix + idx_suffix + ".csv"

    # 保存到生成目录
    output_path = os.path.join(GENERATED_DIR, output_name)
    df.to_csv(output_path, index=False, encoding='utf-8-sig')

    _original_print("[OmniData] 已提取表格（第 " + str(tbl['page']) + " 页，形状 " + str(df.shape) + "）→ " + output_name)

    return df

def load_data(filename, table=None, max_rows=MAX_INPUT_ROWS, **kwargs):
    import sqlite3, pandas as pd
    path = _safe_upload_path(filename)
    ext = os.path.splitext(filename)[1].lower()
    max_rows = _bounded_max_rows(max_rows, ext)
    if ext == ".csv":
        kwargs["nrows"] = min(_bounded_max_rows(kwargs.get("nrows", max_rows), ext), max_rows)
        df = pd.read_csv(path, **kwargs)
        _notice_truncated(filename, kwargs.get("nrows"))
        return df
    if ext in (".xlsx", ".xls"):
        kwargs["nrows"] = min(_bounded_max_rows(kwargs.get("nrows", max_rows), ext), max_rows)
        df = pd.read_excel(path, **kwargs)
        _notice_truncated(filename, kwargs.get("nrows"))
        return df
    if ext == ".json":
        try:
            reader = pd.read_json(path, lines=True, chunksize=max_rows, **kwargs)
            df = next(reader)
            _notice_truncated(filename, max_rows)
            return df
        except (ValueError, StopIteration, TypeError):
            df = pd.read_json(path, **kwargs)
            if len(df) > max_rows:
                df = df.head(max_rows)
                _notice_truncated(filename, max_rows)
            return df
    if ext in (".sqlite", ".db"):
        with sqlite3.connect(path) as conn:
            if table is None:
                tables = pd.read_sql("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name", conn)
                if tables.empty:
                    raise ValueError("SQLite 数据库中没有表")
                table = tables.iloc[0]["name"]
            safe_table = str(table).replace('"', '""')
            df = pd.read_sql(f'SELECT * FROM "{{safe_table}}" LIMIT {{int(max_rows)}}', conn)
            _notice_truncated(filename, max_rows)
            return df
    raise ValueError(f"不支持读取的文件类型: {{ext}}")

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.font_manager as fm
from matplotlib.figure import Figure as _MatplotlibFigure
import os as _os
_cjk_font_paths = [
    _os.path.join(matplotlib.get_data_path(), "fonts", "ttf", "NotoSansCJK-Regular.ttc"),
    _os.path.join(matplotlib.get_data_path(), "fonts", "ttf", "NotoSansSC-Regular.otf"),
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
]
_cjk_found = False
for _cfp in _cjk_font_paths:
    if _os.path.exists(_cfp):
        fm.fontManager.addfont(_cfp)
        _cjk_found = True
        break
if _cjk_found:
    for _f in fm.fontManager.ttflist:
        if "JP" in _f.name or "SC" in _f.name or "CJK" in _f.name:
            plt.rcParams["font.sans-serif"] = [_f.name]
            plt.rcParams["axes.unicode_minus"] = False
            break
_generated_plots = []
_original_pyplot_savefig = plt.savefig
_original_figure_savefig = _MatplotlibFigure.savefig
def _bounded_figure(fig=None):
    fig = fig or plt.gcf()
    w, h = fig.get_size_inches()
    if w > 12 or h > 8:
        fig.set_size_inches(min(w, 12), min(h, 8), forward=True)
def _remember_plot(fname):
    fname_str = str(fname)
    if not fname_str.endswith(".png"):
        return
    if not os.path.isabs(fname_str):
        fname_str = os.path.abspath(fname_str)
    if fname_str not in _generated_plots and len(_generated_plots) < MAX_PLOTS:
        _generated_plots.append(fname_str)
def _patched_pyplot_savefig(fname, *args, **kwargs):
    _bounded_figure()
    kwargs["dpi"] = min(int(kwargs.get("dpi", 120) or 120), 150)
    kwargs.setdefault("bbox_inches", "tight")
    _original_pyplot_savefig(fname, *args, **kwargs)
    _remember_plot(fname)
def _patched_figure_savefig(self, fname, *args, **kwargs):
    _bounded_figure(self)
    kwargs["dpi"] = min(int(kwargs.get("dpi", 120) or 120), 150)
    kwargs.setdefault("bbox_inches", "tight")
    _original_figure_savefig(self, fname, *args, **kwargs)
    _remember_plot(fname)
plt.savefig = _patched_pyplot_savefig
_MatplotlibFigure.savefig = _patched_figure_savefig
def _patched_show():
    if len(_generated_plots) >= MAX_PLOTS:
        return
    fname = os.path.join(GENERATED_DIR, f"plot_{{len(_generated_plots)}}.png")
    _patched_pyplot_savefig(fname, dpi=120, bbox_inches="tight")
plt.show = _patched_show

# ---- Lightweight sandbox hardening for user code ----
import importlib.abc as _importlib_abc
import io as _io

_ALLOWED_READ_ROOTS = [os.path.abspath(UPLOAD_DIR), os.path.abspath(GENERATED_DIR)]
for _candidate in [sys.prefix, getattr(sys, "base_prefix", ""), getattr(sys, "exec_prefix", "")]:
    if _candidate:
        _candidate = os.path.abspath(_candidate)
        if _candidate not in _ALLOWED_READ_ROOTS:
            _ALLOWED_READ_ROOTS.append(_candidate)
for _entry in list(sys.path):
    if _entry and ("site-packages" in _entry or "dist-packages" in _entry):
        _entry = os.path.abspath(_entry)
        if _entry not in _ALLOWED_READ_ROOTS:
            _ALLOWED_READ_ROOTS.append(_entry)

for _font_root in ["/usr/share/fonts", "/usr/local/share/fonts"]:
    if os.path.isdir(_font_root):
        _font_root = os.path.abspath(_font_root)
        if _font_root not in _ALLOWED_READ_ROOTS:
            _ALLOWED_READ_ROOTS.append(_font_root)

_ALLOWED_WRITE_ROOTS = [os.path.abspath(GENERATED_DIR)]
_DENIED_IMPORT_ROOTS = {{
    "aiohttp", "dill", "fcntl", "ftplib", "httpx",
    "pty", "requests", "resource", "smtplib",
    "telnetlib", "websocket", "websockets",
}}
_DENIED_IMPORT_EXACT = {{"http.server", "urllib3"}}

_original_import = builtins.__import__
_original_open = builtins.open
_original_io_open = _io.open
_original_os_open = os.open


def _sandbox_abspath(path):
    if isinstance(path, int):
        return path
    return os.path.abspath(os.path.normpath(os.fspath(path)))


def _is_under(path, roots):
    if isinstance(path, int):
        return True
    path = _sandbox_abspath(path)
    for root in roots:
        try:
            if os.path.commonpath([root, path]) == root:
                return True
        except ValueError:
            continue
    return False


def _is_write_mode(mode):
    return any(flag in str(mode) for flag in ("w", "a", "x", "+"))


def _validate_file_access(path, mode="r"):
    if isinstance(path, int):
        return path
    if _is_write_mode(mode):
        if not _is_under(path, _ALLOWED_WRITE_ROOTS):
            raise PermissionError("沙箱禁止写入工作区外文件")
    elif not _is_under(path, _ALLOWED_READ_ROOTS):
        raise PermissionError("沙箱禁止读取工作区外文件")
    return path


def _sandbox_open(file, mode="r", *args, **kwargs):
    _validate_file_access(file, mode)
    return _original_open(file, mode, *args, **kwargs)


def _sandbox_io_open(file, mode="r", *args, **kwargs):
    _validate_file_access(file, mode)
    return _original_io_open(file, mode, *args, **kwargs)


def _blocked_import(name, globals=None, locals=None, fromlist=(), level=0):
    root = (name or "").split(".")[0]
    if root in _DENIED_IMPORT_ROOTS or name in _DENIED_IMPORT_EXACT:
        raise PermissionError("沙箱禁止导入模块: " + str(name))
    return _original_import(name, globals, locals, fromlist, level)


def _deny_os_call(*args, **kwargs):
    raise PermissionError("沙箱禁止执行系统/进程操作")


def _wrap_path_delete(fn):
    def _wrapped(path, *args, **kwargs):
        if not _is_under(path, _ALLOWED_WRITE_ROOTS):
            raise PermissionError("沙箱禁止修改工作区外文件")
        return fn(path, *args, **kwargs)
    return _wrapped


def _wrap_path_create(fn):
    def _wrapped(path, *args, **kwargs):
        if not _is_under(path, _ALLOWED_WRITE_ROOTS):
            raise PermissionError("沙箱禁止创建工作区外目录")
        return fn(path, *args, **kwargs)
    return _wrapped


def _wrap_two_path_mutation(fn):
    def _wrapped(src, dst, *args, **kwargs):
        if not (_is_under(src, _ALLOWED_WRITE_ROOTS) and _is_under(dst, _ALLOWED_WRITE_ROOTS)):
            raise PermissionError("沙箱禁止移动/替换工作区外文件")
        return fn(src, dst, *args, **kwargs)
    return _wrapped


builtins.open = _sandbox_open
_io.open = _sandbox_io_open
builtins.__import__ = _blocked_import

for _mod_name in list(_DENIED_IMPORT_ROOTS | {{name.split(".")[0] for name in _DENIED_IMPORT_EXACT}}):
    sys.modules.pop(_mod_name, None)

def _deny_network(*args, **kwargs):
    raise PermissionError("沙箱禁止网络访问")

try:
    import socket as _socket
    _socket.socket.connect = _deny_network
    _socket.socket.connect_ex = _deny_network
    _socket.socket.bind = _deny_network
    _socket.socket.listen = _deny_network
    _socket.socket.accept = _deny_network
    _socket.create_connection = _deny_network
    _socket.create_server = _deny_network
except Exception:
    pass
try:
    import urllib.request as _urllib_request
    _urllib_request.urlopen = _deny_network
    _urllib_request.URLopener.open = _deny_network
    _urllib_request.FancyURLopener.open = _deny_network
except Exception:
    pass
try:
    import http.client as _http_client
    _http_client.HTTPConnection.connect = _deny_network
    _http_client.HTTPSConnection.connect = _deny_network
except Exception:
    pass
try:
    import ctypes as _ctypes
    _ctypes.CDLL = _deny_os_call
    _ctypes.PyDLL = _deny_os_call
    _ctypes.WinDLL = _deny_os_call
    _ctypes.OleDLL = _deny_os_call
    _ctypes.cdll.LoadLibrary = _deny_os_call
    _ctypes.pydll.LoadLibrary = _deny_os_call
except Exception:
    pass
try:
    import subprocess as _subprocess
    _subprocess.Popen = _deny_os_call
    _subprocess.run = _deny_os_call
    _subprocess.call = _deny_os_call
    _subprocess.check_call = _deny_os_call
    _subprocess.check_output = _deny_os_call
except Exception:
    pass
try:
    import multiprocessing as _multiprocessing
    _multiprocessing.Process = _deny_os_call
    _multiprocessing.Pool = _deny_os_call
except Exception:
    pass

for _name in ["system", "popen", "fork", "forkpty", "kill", "killpg", "chmod", "chown", "lchmod", "lchown", "link", "symlink"]:
    if hasattr(os, _name):
        setattr(os, _name, _deny_os_call)
for _name in ["spawnl", "spawnle", "spawnlp", "spawnlpe", "spawnv", "spawnve", "spawnvp", "spawnvpe", "execl", "execle", "execlp", "execlpe", "execv", "execve", "execvp", "execvpe"]:
    if hasattr(os, _name):
        setattr(os, _name, _deny_os_call)
for _name in ["remove", "unlink", "rmdir"]:
    if hasattr(os, _name):
        setattr(os, _name, _wrap_path_delete(getattr(os, _name)))
for _name in ["makedirs", "mkdir"]:
    if hasattr(os, _name):
        setattr(os, _name, _wrap_path_create(getattr(os, _name)))
for _name in ["rename", "replace"]:
    if hasattr(os, _name):
        setattr(os, _name, _wrap_two_path_mutation(getattr(os, _name)))
if hasattr(os, "open"):
    def _sandbox_os_open(path, flags, mode=0o777, *args, **kwargs):
        write_flags = 0
        for _flag_name in ["O_WRONLY", "O_RDWR", "O_CREAT", "O_APPEND", "O_TRUNC"]:
            write_flags |= getattr(os, _flag_name, 0)
        _validate_file_access(path, "w" if flags & write_flags else "r")
        return _original_os_open(path, flags, mode, *args, **kwargs)
    os.open = _sandbox_os_open
'''

    epilogue = '''
# Collect results
result = {"plots": [], "generated_files": []}
for pf in _generated_plots[:MAX_PLOTS]:
    if os.path.exists(pf) and os.path.getsize(pf) <= MAX_PLOT_BYTES:
        with open(pf, "rb") as f:
            b64 = base64.b64encode(f.read()).decode("utf-8")
        result["plots"].append(b64)
for f in sorted(os.listdir(GENERATED_DIR)):
    fpath = os.path.join(GENERATED_DIR, f)
    if os.path.isfile(fpath):
        try:
            current_state = (os.path.getmtime(fpath), os.path.getsize(fpath))
        except OSError:
            continue
        if _initial_generated_state.get(f) == current_state:
            continue
        if current_state[1] > MAX_GENERATED_FILE_BYTES:
            _original_print(f"[OmniData] 生成文件 {f} 超过大小限制，保留文件但不建议直接下载。")
        result["generated_files"].append(f)
_original_print("\\n__OMNI_RESULT__:" + json.dumps(result))
'''

    full_code = prologue + "\n" + code + "\n" + epilogue

    fd, tmp_path = tempfile.mkstemp(suffix=".py", prefix="omni_")
    proc = None
    try:
        with os.fdopen(fd, "w") as f:
            f.write(full_code)

        proc = subprocess.Popen(
            [sys.executable, tmp_path],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            cwd=CACHE_DIR,
            env=_safe_env(),
            preexec_fn=_sandbox_preexec(timeout),
        )
        stdout_bytes, stderr_bytes = proc.communicate(timeout=timeout)
        # Force UTF-8 decoding to handle emojis and special characters on Windows
        stdout = stdout_bytes.decode("utf-8", errors="replace")
        stderr = stderr_bytes.decode("utf-8", errors="replace")
    except subprocess.TimeoutExpired:
        if proc:
            proc.kill()
            stdout_bytes, stderr_bytes = proc.communicate()
            stdout = stdout_bytes.decode("utf-8", errors="replace")
            stderr = stderr_bytes.decode("utf-8", errors="replace")
        else:
            stdout, stderr = "", ""
        return {
            "success": False,
            "stdout": _truncate(stdout, MAX_STDOUT_CHARS),
            "stderr": _truncate(stderr, MAX_STDERR_CHARS),
            "error": f"执行超时（>{timeout}s），已终止。请减少数据量或简化分析。",
            "plots": [],
            "generated_files": [],
        }
    except Exception as e:
        logger.error(f"Sandbox execution error: {e}")
        return {"success": False, "stdout": "", "stderr": str(e), "error": str(e), "plots": [], "generated_files": []}
    finally:
        try:
            os.unlink(tmp_path)
        except OSError:
            pass

    success = bool(proc and proc.returncode == 0)
    plots = []
    generated_files = []
    clean_stdout = stdout or ""

    match = re.search(r"__OMNI_RESULT__:(\{.*\})", clean_stdout, re.DOTALL)
    if match:
        try:
            result_data = json.loads(match.group(1))
            plots = result_data.get("plots", [])[:MAX_PLOTS]
            generated_files = result_data.get("generated_files", [])
            clean_stdout = clean_stdout[:match.start()]
        except Exception:
            pass

    stderr = stderr or ""
    if proc and proc.returncode and proc.returncode < 0:
        signal_hint = f"\n进程被系统终止（signal={-proc.returncode}），通常是超时、内存超限或 CPU 限制。"
        stderr = (stderr + signal_hint).strip()

    return {
        "success": success,
        "stdout": _truncate(clean_stdout.strip(), MAX_STDOUT_CHARS),
        "stderr": _truncate(stderr.strip(), MAX_STDERR_CHARS),
        "plots": plots,
        "generated_files": generated_files,
        "return_code": proc.returncode if proc else None,
    }
