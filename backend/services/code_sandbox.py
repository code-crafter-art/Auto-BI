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
MAX_STDOUT_CHARS = int(os.getenv("OMNI_MAX_STDOUT_CHARS", "20000"))
MAX_STDERR_CHARS = int(os.getenv("OMNI_MAX_STDERR_CHARS", "12000"))
MAX_PLOTS = int(os.getenv("OMNI_MAX_PLOTS", "3"))
MAX_PLOT_BYTES = int(os.getenv("OMNI_MAX_PLOT_BYTES", str(3 * 1024 * 1024)))
MAX_GENERATED_FILE_BYTES = int(os.getenv("OMNI_MAX_GENERATED_FILE_BYTES", str(30 * 1024 * 1024)))
# Keep the child comfortably below 4GB so the API/frontend still have RAM.
SANDBOX_MEMORY_MB = int(os.getenv("OMNI_SANDBOX_MEMORY_MB", "1536"))
os.makedirs(CACHE_DIR, exist_ok=True)

SAMPLE_EXTENSIONS = (".csv", ".xlsx", ".xls", ".sqlite", ".db", ".json")
LEGACY_SAMPLE_FILENAMES = {
    "olist_customers_dataset.csv",
    "olist_geolocation_dataset.csv",
    "olist_order_items_dataset.csv",
    "olist_order_payments_dataset.csv",
    "olist_order_reviews_dataset.csv",
    "olist_orders_dataset.csv",
    "olist_products_dataset.csv",
    "olist_sellers_dataset.csv",
    "product_category_name_translation.csv",
}


def _sync_bundled_samples(upload_dir: str):
    """Keep the lightweight bundled demo sample available and remove old Olist sample files."""
    try:
        import shutil
        for legacy_name in LEGACY_SAMPLE_FILENAMES:
            legacy_path = os.path.join(upload_dir, legacy_name)
            if os.path.exists(legacy_path):
                os.remove(legacy_path)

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
    env = {**os.environ, "PYTHONIOENCODING": "utf-8"}
    # Scientific Python libraries can spawn many threads by default. On 4C/4G this hurts responsiveness.
    for key in [
        "OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS",
        "VECLIB_MAXIMUM_THREADS", "BLIS_NUM_THREADS",
    ]:
        env[key] = "1"
    env.setdefault("MPLBACKEND", "Agg")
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
MAX_INPUT_ROWS = {MAX_INPUT_ROWS!r}
MAX_STDOUT_CHARS = {MAX_STDOUT_CHARS!r}
MAX_PLOTS = {MAX_PLOTS!r}
MAX_PLOT_BYTES = {MAX_PLOT_BYTES!r}
MAX_GENERATED_FILE_BYTES = {MAX_GENERATED_FILE_BYTES!r}
os.makedirs(GENERATED_DIR, exist_ok=True)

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

def load_data(filename, table=None, max_rows=MAX_INPUT_ROWS, **kwargs):
    import sqlite3, pandas as pd
    path = _safe_upload_path(filename)
    ext = os.path.splitext(filename)[1].lower()
    if max_rows is None or max_rows <= 0:
        max_rows = MAX_INPUT_ROWS
    if ext == ".csv":
        kwargs.setdefault("nrows", max_rows)
        df = pd.read_csv(path, **kwargs)
        _notice_truncated(filename, kwargs.get("nrows"))
        return df
    if ext in (".xlsx", ".xls"):
        kwargs.setdefault("nrows", max_rows)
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
_original_savefig = plt.savefig
def _bounded_figure():
    fig = plt.gcf()
    w, h = fig.get_size_inches()
    if w > 12 or h > 8:
        fig.set_size_inches(min(w, 12), min(h, 8), forward=True)
def _patched_savefig(fname, *args, **kwargs):
    _bounded_figure()
    kwargs["dpi"] = min(int(kwargs.get("dpi", 120) or 120), 150)
    kwargs.setdefault("bbox_inches", "tight")
    _original_savefig(fname, *args, **kwargs)
    fname_str = str(fname)
    if fname_str.endswith(".png") and fname_str not in _generated_plots and len(_generated_plots) < MAX_PLOTS:
        _generated_plots.append(fname_str)
plt.savefig = _patched_savefig
def _patched_show():
    if len(_generated_plots) >= MAX_PLOTS:
        return
    fname = os.path.join(GENERATED_DIR, f"plot_{{len(_generated_plots)}}.png")
    _patched_savefig(fname, dpi=120, bbox_inches="tight")
plt.show = _patched_show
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
        if os.path.getsize(fpath) > MAX_GENERATED_FILE_BYTES:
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
            text=True,
            env=_safe_env(),
            preexec_fn=_sandbox_preexec(timeout),
        )
        stdout, stderr = proc.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        if proc:
            proc.kill()
            stdout, stderr = proc.communicate()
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
