"""
Python code execution sandbox using subprocess.
Executes code with pre-installed scientific packages (pandas, numpy, matplotlib, scipy).
Files stored in per-user temp cache dirs, auto-cleaned on logout or after inactivity.
"""
import os
import subprocess
import sys
import tempfile
import logging
import re
import base64
import time
import threading

logger = logging.getLogger(__name__)

# Base cache directory
CACHE_DIR = os.path.join(tempfile.gettempdir(), "auto-bi-omni-cache")
EXECUTION_TIMEOUT = 120  # seconds
USER_TTL = 300  # 5 minutes: user dirs cleaned after this
os.makedirs(CACHE_DIR, exist_ok=True)


def get_user_upload_dir(user_id: int) -> str:
    """Get the upload directory for a specific user. Auto-loads sample data on first access."""
    d = os.path.join(CACHE_DIR, "uploaded", f"user_{user_id}")
    if not os.path.exists(d):
        os.makedirs(d, exist_ok=True)
        # Copy sample data from WorkSpace/data/ on first access
        try:
            data_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "data")
            if os.path.exists(data_dir):
                import shutil
                loaded = 0
                for f in sorted(os.listdir(data_dir)):
                    src = os.path.join(data_dir, f)
                    if os.path.isfile(src) and f.endswith(('.csv', '.xlsx', '.xls', '.sqlite', '.db')):
                        shutil.copy2(src, os.path.join(d, f))
                        loaded += 1
                if loaded:
                    logger.info(f"  [User {user_id}] Loaded {loaded} sample data files")
        except Exception as e:
            logger.warning(f"  [User {user_id}] Failed to load samples: {e}")
    # Touch the dir to update mtime (for cleanup tracking)
    os.utime(d, None)
    return d


def get_user_generated_dir(user_id: int) -> str:
    """Get the generated files directory for a specific user. Created on first access."""
    d = os.path.join(CACHE_DIR, "generated", f"user_{user_id}")
    os.makedirs(d, exist_ok=True)
    # Touch the dir to update mtime (for cleanup tracking)
    os.utime(d, None)
    return d


def _dir_age(path: str) -> float:
    """Directory age in seconds (based on mtime, or max of contents)."""
    if not os.path.exists(path):
        return 0
    # Use the dir's own mtime as baseline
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
    """Remove user directories that haven't been accessed in ttl seconds."""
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


def execute_code(code: str, user_id: int, timeout: int = EXECUTION_TIMEOUT) -> dict:
    """
    Execute Python code in an isolated subprocess with per-user paths.

    Returns:
        {
            "success": bool,
            "stdout": str,
            "stderr": str,
            "plots": [str],     # base64-encoded PNG images
            "generated_files": [str],
        }
    """
    upload_dir = get_user_upload_dir(user_id)
    generated_dir = get_user_generated_dir(user_id)
    os.makedirs(generated_dir, exist_ok=True)

    prologue = (
        "import os, sys, json, base64\n"
        f'GENERATED_DIR = {repr(generated_dir)}\n'
        f'UPLOAD_DIR = {repr(upload_dir)}\n'
        'os.makedirs(GENERATED_DIR, exist_ok=True)\n'
        # Matplotlib Chinese font support
        'import matplotlib\n'
        'matplotlib.use("Agg")\n'
        'import matplotlib.pyplot as plt\n'
        'import matplotlib.font_manager as fm\n'
        'import os as _os\n'
        '_cjk_font_paths = [\n'
        '    _os.path.join(matplotlib.get_data_path(), "fonts", "ttf", "NotoSansCJK-Regular.ttc"),\n'
        '    _os.path.join(matplotlib.get_data_path(), "fonts", "ttf", "NotoSansSC-Regular.otf"),\n'
        '    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",\n'
        ']\n'
        '_cjk_found = False\n'
        'for _cfp in _cjk_font_paths:\n'
        '    if _os.path.exists(_cfp):\n'
        '        fm.fontManager.addfont(_cfp)\n'
        '        _cjk_found = True\n'
        '        break\n'
        'if _cjk_found:\n'
        '    for _f in fm.fontManager.ttflist:\n'
        '        if "JP" in _f.name or "SC" in _f.name or "CJK" in _f.name:\n'
        '            plt.rcParams["font.sans-serif"] = [_f.name]\n'
        '            plt.rcParams["axes.unicode_minus"] = False\n'
        '            break\n'
        '_generated_plots = []\n'
        '_original_savefig = plt.savefig\n'
        '_generated_files_list = []\n'
        'def _patched_savefig(fname, *args, **kwargs):\n'
        '    _original_savefig(fname, *args, **kwargs)\n'
        '    if fname.endswith(".png"):\n'
        '        _generated_plots.append(fname)\n'
        'plt.savefig = _patched_savefig\n'
        'def _patched_show():\n'
        '    fname = os.path.join(GENERATED_DIR, f"plot_{len(_generated_plots)}.png")\n'
        '    plt.savefig(fname, dpi=150, bbox_inches="tight")\n'
        '    _generated_plots.append(fname)\n'
        'plt.show = _patched_show\n'
    )

    epilogue = (
        '\n# Collect results\n'
        'import glob\n'
        'result = {\n'
        '    "plots": [],\n'
        '    "generated_files": [],\n'
        '}\n'
        'for pf in _generated_plots:\n'
        '    if os.path.exists(pf):\n'
        '        with open(pf, "rb") as f:\n'
        '            b64 = base64.b64encode(f.read()).decode("utf-8")\n'
        '        result["plots"].append(b64)\n'
        'for f in sorted(os.listdir(GENERATED_DIR)):\n'
        '    fpath = os.path.join(GENERATED_DIR, f)\n'
        '    if os.path.isfile(fpath):\n'
        '        result["generated_files"].append(f)\n'
        'print("\\n__OMNI_RESULT__:" + json.dumps(result))\n'
    )

    full_code = prologue + "\n" + code + "\n" + epilogue

    fd, tmp_path = tempfile.mkstemp(suffix=".py", prefix="omni_")
    try:
        with os.fdopen(fd, "w") as f:
            f.write(full_code)

        proc = subprocess.Popen(
            [sys.executable, tmp_path],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            cwd=CACHE_DIR,
            text=True,
            env={**os.environ, "PYTHONIOENCODING": "utf-8"},
        )
        stdout, stderr = proc.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        proc.kill()
        stdout, stderr = proc.communicate()
        return {"success": False, "stdout": stdout or "", "stderr": stderr or "", "error": "执行超时"}
    except Exception as e:
        logger.error(f"Sandbox execution error: {e}")
        return {"success": False, "stdout": "", "stderr": str(e), "error": str(e)}
    finally:
        try:
            os.unlink(tmp_path)
        except OSError:
            pass

    success = proc.returncode == 0
    plots = []
    generated_files = []
    clean_stdout = stdout or ""

    match = re.search(r"__OMNI_RESULT__:(\{.*\})", clean_stdout, re.DOTALL)
    if match:
        try:
            import json
            result_data = json.loads(match.group(1))
            plots = result_data.get("plots", [])
            generated_files = result_data.get("generated_files", [])
            clean_stdout = clean_stdout[:match.start()]
        except Exception:
            pass

    return {
        "success": success,
        "stdout": clean_stdout.strip(),
        "stderr": stderr.strip() if stderr else "",
        "plots": plots,
        "generated_files": generated_files,
        "return_code": proc.returncode,
    }
