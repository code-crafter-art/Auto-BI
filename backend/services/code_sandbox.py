"""
Python 分析代码沙箱服务 v3

双层隔离策略（如实上报 sandbox_mode）：
1. 优先 Docker 隔离容器 (--network none --read-only --memory=512m --cpus=1 --pids-limit=64)
   仅当进程有权限连接 Docker daemon 且镜像可用时启用；
2. 降级为加固子进程 (subprocess_hardened)：
   - 静态 AST 安全检查：拦截危险 import、eval/exec/compile、__subclasses__/__globals__ 逃逸属性
   - 剥离宿主机环境变量 / 密钥
   - 限制 CPU 时间、生成文件大小、执行超时、输出长度和图表数量
   - 避免使用误杀 OpenBLAS/NumPy 虚拟内存映射的 RLIMIT_AS
"""
from __future__ import annotations

import ast
import base64
import json
import logging
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from typing import Optional

from config import settings

logger = logging.getLogger(__name__)

CACHE_DIR = os.path.join(tempfile.gettempdir(), "auto-bi-omni-cache")
EXECUTION_TIMEOUT = int(os.getenv("OMNI_EXECUTION_TIMEOUT", "60"))
USER_TTL = int(os.getenv("OMNI_USER_TTL", "1800"))
MAX_INPUT_ROWS = int(os.getenv("OMNI_MAX_INPUT_ROWS", "100000"))
MAX_EXCEL_ROWS = int(os.getenv("OMNI_MAX_EXCEL_ROWS", "50000"))
MAX_STDOUT_CHARS = int(os.getenv("OMNI_MAX_STDOUT_CHARS", "16000"))
MAX_STDERR_CHARS = int(os.getenv("OMNI_MAX_STDERR_CHARS", "8000"))
MAX_PLOTS = int(os.getenv("OMNI_MAX_PLOTS", "3"))
MAX_PLOT_BYTES = int(os.getenv("OMNI_MAX_PLOT_BYTES", str(3 * 1024 * 1024)))
MAX_GENERATED_FILE_BYTES = int(os.getenv("OMNI_MAX_GENERATED_FILE_BYTES", str(20 * 1024 * 1024)))
os.makedirs(CACHE_DIR, exist_ok=True)

SAMPLE_EXTENSIONS = (".csv", ".xlsx", ".xls", ".sqlite", ".db", ".json", ".parquet")

_FORBIDDEN_IMPORTS = {
    "subprocess", "socket", "ctypes", "multiprocessing", "urllib", "http",
    "requests", "httpx", "aiohttp", "ftplib", "smtplib", "shutil", "signal",
    "pty", "fcntl", "termios", "resource", "importlib", "webbrowser", "pickle",
    "marshal", "popen2", "commands", "paramiko", "telnetlib", "ssl", "asyncio",
}
_FORBIDDEN_CALLS = {"eval", "exec", "compile", "__import__", "breakpoint", "input"}
_FORBIDDEN_ATTRS = {
    "__subclasses__", "__bases__", "__mro__", "__globals__", "__builtins__",
    "__code__", "__closure__", "__dict__", "system", "popen", "fork", "kill",
    "execv", "execl", "spawnv", "spawnl", "posix_spawn",
}

_DOCKER_CHECK_CACHE: dict[str, Optional[bool]] = {"available": None}


def _check_docker_sandbox_available() -> bool:
    mode = (settings.SANDBOX_MODE or "auto").lower()
    if mode == "subprocess":
        return False
    if _DOCKER_CHECK_CACHE["available"] is not None:
        return bool(_DOCKER_CHECK_CACHE["available"])
    docker_bin = shutil.which("docker")
    if not docker_bin:
        _DOCKER_CHECK_CACHE["available"] = False
        return False
    try:
        proc = subprocess.run([docker_bin, "info"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=3)
        ok = proc.returncode == 0
    except Exception:
        ok = False
    _DOCKER_CHECK_CACHE["available"] = ok
    return ok


def static_ast_check(code: str) -> list[str]:
    """静态 AST 安全审查，拦截常见沙箱逃逸模式"""
    issues: list[str] = []
    try:
        tree = ast.parse(code)
    except SyntaxError as exc:
        return [f"语法错误 (line {exc.lineno}): {exc.msg}"]

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                root = alias.name.split(".")[0]
                if root in _FORBIDDEN_IMPORTS:
                    issues.append(f"禁止导入模块: {alias.name}")
        elif isinstance(node, ast.ImportFrom):
            root = (node.module or "").split(".")[0]
            if root in _FORBIDDEN_IMPORTS:
                issues.append(f"禁止从受限模块导入: {node.module}")
        elif isinstance(node, ast.Call):
            if isinstance(node.func, ast.Name) and node.func.id in _FORBIDDEN_CALLS:
                issues.append(f"禁止调用危险函数: {node.func.id}()")
            elif isinstance(node.func, ast.Attribute) and node.func.attr in {"system", "popen", "fork", "kill", "execv", "execl"}:
                issues.append(f"禁止调用危险方法: .{node.func.attr}()")
        elif isinstance(node, ast.Attribute):
            if node.attr in _FORBIDDEN_ATTRS:
                issues.append(f"禁止访问受限属性: {node.attr}")
    return sorted(set(issues))


def _sync_bundled_samples(upload_dir: str) -> int:
    try:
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
    except Exception as exc:
        logger.warning(f"[Samples] 同步示例文件失败: {exc}")
        return 0


def get_user_upload_dir(user_id: int) -> str:
    d = os.path.join(CACHE_DIR, "uploaded", f"user_{user_id}")
    os.makedirs(d, exist_ok=True)
    _sync_bundled_samples(d)
    os.utime(d, None)
    return d


def get_user_generated_dir(user_id: int) -> str:
    d = os.path.join(CACHE_DIR, "generated", f"user_{user_id}")
    os.makedirs(d, exist_ok=True)
    os.utime(d, None)
    return d


def _dir_age(path: str) -> float:
    return (time.time() - os.path.getmtime(path)) if os.path.exists(path) else 0.0


def clean_user_data(user_id: int) -> None:
    for base_dir in (os.path.join(CACHE_DIR, "uploaded"), os.path.join(CACHE_DIR, "generated")):
        user_dir = os.path.join(base_dir, f"user_{user_id}")
        if os.path.exists(user_dir):
            shutil.rmtree(user_dir, ignore_errors=True)


def clean_expired_user_dirs(ttl: int = USER_TTL) -> None:
    for base_dir in (os.path.join(CACHE_DIR, "uploaded"), os.path.join(CACHE_DIR, "generated")):
        if not os.path.isdir(base_dir):
            continue
        for dirname in os.listdir(base_dir):
            dirpath = os.path.join(base_dir, dirname)
            if os.path.isdir(dirpath) and dirname.startswith("user_") and _dir_age(dirpath) > ttl:
                shutil.rmtree(dirpath, ignore_errors=True)


def start_cleanup_thread(interval: float = 120.0) -> None:
    def _loop():
        while True:
            time.sleep(interval)
            try:
                clean_expired_user_dirs()
            except Exception as exc:
                logger.warning(f"[Cache] Cleanup error: {exc}")

    threading.Thread(target=_loop, daemon=True).start()


def _truncate(text: Optional[str], limit: int) -> str:
    text = text or ""
    if len(text) <= limit:
        return text
    return text[:limit] + f"\n...（输出过长，已截断至 {limit} 字符）"


def _sandbox_preexec(timeout: int):
    def _apply():
        try:
            import resource
            resource.setrlimit(resource.RLIMIT_CPU, (max(10, timeout + 5), max(15, timeout + 10)))
            resource.setrlimit(resource.RLIMIT_FSIZE, (MAX_GENERATED_FILE_BYTES, MAX_GENERATED_FILE_BYTES))
        except Exception:
            pass
    return _apply if os.name == "posix" else None


def _safe_env() -> dict[str, str]:
    env = {
        "PYTHONIOENCODING": "utf-8",
        "MPLBACKEND": "Agg",
        "PATH": "/usr/local/bin:/usr/bin:/bin",
    }
    for k in (
        "OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS",
        "NUMEXPR_NUM_THREADS", "VECLIB_MAXIMUM_THREADS", "BLIS_NUM_THREADS",
    ):
        env[k] = "1"
    return env


def _build_wrapper_script(code: str, upload_dir: str, generated_dir: str) -> str:
    prologue = f"""
import os, sys, json, base64, builtins, warnings
warnings.filterwarnings("ignore")
UPLOAD_DIR = {upload_dir!r}
GENERATED_DIR = {generated_dir!r}
os.environ["TMPDIR"] = GENERATED_DIR
os.environ["TEMP"] = GENERATED_DIR
os.environ["TMP"] = GENERATED_DIR
os.makedirs(GENERATED_DIR, exist_ok=True)
MAX_INPUT_ROWS = {MAX_INPUT_ROWS!r}
MAX_EXCEL_ROWS = {MAX_EXCEL_ROWS!r}
MAX_STDOUT_CHARS = {MAX_STDOUT_CHARS!r}
MAX_PLOTS = {MAX_PLOTS!r}
MAX_PLOT_BYTES = {MAX_PLOT_BYTES!r}

_initial_state = {{}}
for _n in os.listdir(GENERATED_DIR):
    _p = os.path.join(GENERATED_DIR, _n)
    if os.path.isfile(_p):
        try:
            _initial_state[_n] = (os.path.getmtime(_p), os.path.getsize(_p))
        except OSError:
            pass

# Runtime filesystem confinement (defense-in-depth for subprocess_hardened mode)
_orig_open = builtins.open
_orig_listdir = os.listdir
_orig_scandir = os.scandir
_orig_remove = os.remove
_orig_unlink = os.unlink
_orig_rename = os.rename
_orig_rmdir = os.rmdir
_orig_makedirs = os.makedirs
_orig_walk = os.walk

_READ_ROOTS = tuple(
    os.path.realpath(r)
    for r in (UPLOAD_DIR, GENERATED_DIR, sys.prefix, sys.base_prefix)
    if r
)
_WRITE_ROOTS = (os.path.realpath(GENERATED_DIR),)

def _is_under_roots(path_obj, roots):
    try:
        if isinstance(path_obj, int):
            return False
        raw = os.fspath(path_obj)
        if isinstance(raw, bytes):
            raw = raw.decode("utf-8", errors="ignore")
        rp = os.path.realpath(os.path.abspath(raw))
        for root in roots:
            try:
                if os.path.commonpath([root, rp]) == root:
                    return True
            except ValueError:
                continue
        return False
    except Exception:
        return False

def _guard_file_access(path_obj, mode="r"):
    if isinstance(path_obj, int):
        raise PermissionError("禁止按文件描述符访问宿主机资源")
    is_write = any(ch in str(mode or "r") for ch in ("w", "a", "x", "+"))
    roots = _WRITE_ROOTS if is_write else _READ_ROOTS
    if not _is_under_roots(path_obj, roots):
        action = "写入" if is_write else "读取"
        raise PermissionError(f"沙箱安全拦截：禁止{{action}}工作目录外的路径")

def _guarded_open(file, mode="r", *args, **kwargs):
    _guard_file_access(file, mode)
    return _orig_open(file, mode, *args, **kwargs)

def _guarded_dir_read(orig_fn, path="."):
    if not _is_under_roots(path, _READ_ROOTS):
        raise PermissionError("沙箱安全拦截：禁止遍历工作目录外的路径")
    return orig_fn(path)

def _guarded_write_path_op(orig_fn, path, *args, **kwargs):
    if not _is_under_roots(path, _WRITE_ROOTS):
        raise PermissionError("沙箱安全拦截：禁止修改工作目录外的文件")
    return orig_fn(path, *args, **kwargs)

import io as _io
import pathlib as _pathlib
builtins.open = _guarded_open
_io.open = _guarded_open
os.listdir = lambda path=".": _guarded_dir_read(_orig_listdir, path)
os.scandir = lambda path=".": _guarded_dir_read(_orig_scandir, path)
os.walk = lambda top, *a, **kw: (_guarded_dir_read(lambda p: _orig_walk(p, *a, **kw), top))
os.remove = lambda path, *a, **kw: _guarded_write_path_op(_orig_remove, path, *a, **kw)
os.unlink = lambda path, *a, **kw: _guarded_write_path_op(_orig_unlink, path, *a, **kw)
os.rmdir = lambda path, *a, **kw: _guarded_write_path_op(_orig_rmdir, path, *a, **kw)
os.makedirs = lambda path, *a, **kw: _guarded_write_path_op(_orig_makedirs, path, *a, **kw)
os.rename = lambda src, dst, *a, **kw: (
    _guard_file_access(src, "w"),
    _guard_file_access(dst, "w"),
    _orig_rename(src, dst, *a, **kw),
)[-1]
_orig_path_open = _pathlib.Path.open
def _guarded_path_open(self, mode="r", *args, **kwargs):
    _guard_file_access(self, mode)
    return _orig_path_open(self, mode, *args, **kwargs)
_pathlib.Path.open = _guarded_path_open

_printed = 0
_orig_print = builtins.print
def _bounded_print(*args, **kwargs):
    global _printed
    txt = " ".join(str(a) for a in args)
    rem = MAX_STDOUT_CHARS - _printed
    if rem <= 0:
        return
    if len(txt) > rem:
        txt = txt[:rem] + "\\n...（已截断）"
    _printed += len(txt) + 1
    _orig_print(txt, **{{k: v for k, v in kwargs.items() if k in ("sep", "end", "file", "flush")}})
builtins.print = _bounded_print

def _safe_path(base, name):
    p = os.path.abspath(os.path.normpath(os.path.join(base, name)))
    if os.path.commonpath([os.path.abspath(base), p]) != os.path.abspath(base):
        raise ValueError("非法文件路径")
    return p

def list_sqlite_tables(filename):
    import sqlite3, pandas as pd
    p = _safe_path(UPLOAD_DIR, filename)
    with sqlite3.connect(f"file:{{p}}?mode=ro", uri=True) as con:
        return pd.read_sql("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name", con)["name"].tolist()

def load_data(filename, table=None, max_rows=MAX_INPUT_ROWS, **kwargs):
    import pandas as pd
    p = _safe_path(UPLOAD_DIR, filename)
    ext = os.path.splitext(p)[1].lower()
    cap = max(1, min(int(max_rows or MAX_INPUT_ROWS), MAX_INPUT_ROWS))
    if ext == ".csv":
        return pd.read_csv(p, nrows=cap, **kwargs)
    if ext in (".xlsx", ".xls"):
        return pd.read_excel(p, nrows=min(cap, MAX_EXCEL_ROWS), **kwargs)
    if ext == ".parquet":
        df = pd.read_parquet(p, **kwargs)
        return df.head(cap)
    if ext == ".json":
        try:
            df = pd.read_json(p, lines=True, **kwargs)
        except ValueError:
            df = pd.read_json(p, **kwargs)
        return df.head(cap)
    if ext in (".sqlite", ".db"):
        import sqlite3
        tables = list_sqlite_tables(filename)
        t = table or (tables[0] if tables else None)
        if not t:
            raise ValueError("SQLite 文件不包含表")
        with sqlite3.connect(f"file:{{p}}?mode=ro", uri=True) as con:
            return pd.read_sql_query(f'SELECT * FROM "{{t}}" LIMIT {{cap}}', con)
    raise ValueError(f"不支持的文件类型: {{ext}}")

def load_pdf(filename, max_pages=20, max_chars=20000):
    import fitz
    p = _safe_path(UPLOAD_DIR, filename)
    doc = fitz.open(p)
    try:
        texts, tables = [], []
        pages = min(int(max_pages), doc.page_count)
        for i in range(pages):
            page = doc.load_page(i)
            t = (page.get_text("text", sort=True) or "").strip()
            if t:
                texts.append(f"[Page {{i+1}}]\\n" + t)
            try:
                found = page.find_tables()
                if found and found.tables:
                    for ti, tbl in enumerate(found.tables):
                        df = tbl.to_pandas()
                        tables.append({{"page": i+1, "table_index": ti, "headers": df.columns.tolist(), "data": df.values.tolist()}})
            except Exception:
                pass
        full_text = "\\n\\n".join(texts)[:max_chars]
        return {{"text": full_text, "page_count": doc.page_count, "pages_read": pages, "tables": tables}}
    finally:
        doc.close()

_saved_plots = []
try:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams["axes.unicode_minus"] = False
    plt.rcParams["font.sans-serif"] = ["Noto Sans CJK SC", "WenQuanYi Micro Hei", "SimHei", "Microsoft YaHei", "DejaVu Sans"]

    _orig_savefig = plt.savefig
    def _tracked_savefig(fname, *args, **kwargs):
        if isinstance(fname, str):
            if not os.path.isabs(fname):
                fname = os.path.join(GENERATED_DIR, fname)
            fname = _safe_path(GENERATED_DIR, os.path.relpath(fname, GENERATED_DIR))
            if len(_saved_plots) >= MAX_PLOTS:
                return
            _saved_plots.append(fname)
        return _orig_savefig(fname, *args, **kwargs)
    plt.savefig = _tracked_savefig
except ImportError:
    plt = None
"""

    epilogue = """
_result = {"plots": [], "generated_files": []}
for _pf in _saved_plots[:MAX_PLOTS]:
    if os.path.exists(_pf) and os.path.getsize(_pf) <= MAX_PLOT_BYTES:
        with open(_pf, "rb") as _f:
            _result["plots"].append(base64.b64encode(_f.read()).decode("utf-8"))
for _name in sorted(os.listdir(GENERATED_DIR)):
    _fp = os.path.join(GENERATED_DIR, _name)
    if os.path.isfile(_fp):
        try:
            _cur = (os.path.getmtime(_fp), os.path.getsize(_fp))
        except OSError:
            continue
        if _initial_state.get(_name) != _cur:
            _result["generated_files"].append(_name)
_orig_print("\\n__OMNI_RESULT__:" + json.dumps(_result))
"""
    return prologue + "\n" + code + "\n" + epilogue


def execute_code(code: str, user_id: int, timeout: int = EXECUTION_TIMEOUT) -> dict:
    timeout = max(5, min(int(timeout or EXECUTION_TIMEOUT), EXECUTION_TIMEOUT))
    ast_issues = static_ast_check(code)
    if ast_issues:
        return {
            "success": False,
            "stdout": "",
            "stderr": "静态安全检查拦截：\n- " + "\n- ".join(ast_issues),
            "error": "静态安全检查未通过",
            "plots": [],
            "generated_files": [],
            "sandbox_mode": "ast_blocked",
        }

    upload_dir = get_user_upload_dir(user_id)
    generated_dir = get_user_generated_dir(user_id)
    os.makedirs(generated_dir, exist_ok=True)

    use_docker = _check_docker_sandbox_available()
    sandbox_mode = "docker" if use_docker else "subprocess_hardened"

    container_upload = "/sandbox/upload" if use_docker else upload_dir
    container_gen = "/sandbox/generated" if use_docker else generated_dir
    full_code = _build_wrapper_script(code, container_upload, container_gen)

    fd, tmp_path = tempfile.mkstemp(suffix=".py", prefix="omni_", dir=generated_dir if use_docker else None)
    proc = None
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(full_code)

        if use_docker:
            script_name = os.path.basename(tmp_path)
            cmd = [
                "docker", "run", "--rm",
                "--network", "none",
                "--read-only",
                "--memory", "512m",
                "--cpus", "1",
                "--pids-limit", "64",
                "--tmpfs", "/tmp:size=128m",
                "-v", f"{upload_dir}:/sandbox/upload:ro",
                "-v", f"{generated_dir}:/sandbox/generated:rw",
                "python:3.11-slim",
                "python", f"/sandbox/generated/{script_name}",
            ]
            proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        else:
            proc = subprocess.Popen(
                [sys.executable, tmp_path],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                cwd=generated_dir,
                env=_safe_env(),
                preexec_fn=_sandbox_preexec(timeout),
            )

        stdout_b, stderr_b = proc.communicate(timeout=timeout)
        stdout = stdout_b.decode("utf-8", errors="replace")
        stderr = stderr_b.decode("utf-8", errors="replace")
    except subprocess.TimeoutExpired:
        if proc:
            proc.kill()
            proc.communicate()
        return {
            "success": False,
            "stdout": "",
            "stderr": f"执行超时（>{timeout}s），已强制终止。",
            "error": "执行超时",
            "plots": [],
            "generated_files": [],
            "sandbox_mode": sandbox_mode,
        }
    except Exception as exc:
        logger.error(f"Sandbox error: {exc}")
        return {
            "success": False,
            "stdout": "",
            "stderr": str(exc),
            "error": str(exc),
            "plots": [],
            "generated_files": [],
            "sandbox_mode": sandbox_mode,
        }
    finally:
        try:
            os.unlink(tmp_path)
        except OSError:
            pass

    plots, generated_files = [], []
    clean_stdout = stdout
    match = re.search(r"__OMNI_RESULT__:(\{.*\})", stdout, re.DOTALL)
    if match:
        try:
            payload = json.loads(match.group(1))
            plots = payload.get("plots", [])[:MAX_PLOTS]
            generated_files = payload.get("generated_files", [])
            clean_stdout = stdout[: match.start()]
        except Exception:
            pass

    return {
        "success": bool(proc and proc.returncode == 0),
        "stdout": _truncate(clean_stdout.strip(), MAX_STDOUT_CHARS),
        "stderr": _truncate(stderr.strip(), MAX_STDERR_CHARS),
        "plots": plots,
        "generated_files": generated_files,
        "return_code": proc.returncode if proc else None,
        "sandbox_mode": sandbox_mode,
    }
