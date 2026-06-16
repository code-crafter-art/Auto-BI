"""Whitelist-based dependency installer for generated analysis code."""
from __future__ import annotations

import importlib.util
import os
import re
import subprocess
import sys
import threading
from dataclasses import asdict, dataclass
from pathlib import Path

INSTALL_TIMEOUT = int(os.getenv("OMNI_PIP_INSTALL_TIMEOUT", "180"))
VERIFY_TIMEOUT = int(os.getenv("OMNI_PIP_VERIFY_TIMEOUT", "30"))
OUTPUT_TAIL_CHARS = 4000

BASE_DIR = Path(__file__).resolve().parents[1]
REQUIREMENTS_PATH = BASE_DIR / "requirements.txt"
_install_lock = threading.Lock()

# Keep this list conservative: data/BI oriented, no deep-learning or large geo stacks by default.
MODULE_TO_REQUIREMENT = {
    "cv2": "opencv-python-headless",
    "PIL": "Pillow",
    "yaml": "PyYAML",
    "bs4": "beautifulsoup4",
    "lxml": "lxml",
    "skimage": "scikit-image",
    "nltk": "nltk",
    "jieba": "jieba",
    "faker": "Faker",
    "pyecharts": "pyecharts",
    "folium": "folium",
    "geopy": "geopy",
    "opencc": "opencc-python-reimplemented",
}

_MISSING_PATTERNS = [
    re.compile(r"ModuleNotFoundError:\s+No module named ['\"]([^'\"]+)['\"]"),
    re.compile(r"ImportError:\s+No module named ['\"]?([A-Za-z0-9_.-]+)['\"]?"),
    re.compile(r"No module named ['\"]([^'\"]+)['\"]"),
]


@dataclass
class DependencyRepairResult:
    attempted: bool = False
    installed: bool = False
    retried: bool = False
    module: str | None = None
    requirement: str | None = None
    message: str = ""
    pip_output_tail: str = ""

    def to_dict(self) -> dict:
        return asdict(self)


def detect_missing_module(output: str) -> str | None:
    """Extract the top-level missing module from Python stderr/stdout."""
    text = output or ""
    for pattern in _MISSING_PATTERNS:
        match = pattern.search(text)
        if match:
            module = match.group(1).strip().split(".")[0]
            if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", module):
                return module
    return None


def requirement_for_module(module: str | None) -> str | None:
    if not module:
        return None
    return MODULE_TO_REQUIREMENT.get(module)


def _tail(text: str) -> str:
    text = text or ""
    if len(text) <= OUTPUT_TAIL_CHARS:
        return text
    return text[-OUTPUT_TAIL_CHARS:]


def _requirement_present(requirement: str) -> bool:
    if not REQUIREMENTS_PATH.exists():
        return False
    wanted = requirement.lower().strip()
    for line in REQUIREMENTS_PATH.read_text(encoding="utf-8").splitlines():
        raw = line.strip()
        if not raw or raw.startswith("#"):
            continue
        if raw.lower() == wanted:
            return True
    return False


def _append_requirement(requirement: str) -> None:
    if _requirement_present(requirement):
        return
    existing = REQUIREMENTS_PATH.read_text(encoding="utf-8") if REQUIREMENTS_PATH.exists() else ""
    suffix = "" if existing.endswith("\n") or not existing else "\n"
    REQUIREMENTS_PATH.write_text(existing + suffix + requirement + "\n", encoding="utf-8")


def _module_importable(module: str) -> bool:
    return importlib.util.find_spec(module) is not None


def _verify_import(module: str) -> tuple[bool, str]:
    proc = subprocess.run(
        [sys.executable, "-c", f"import {module}; print('ok')"],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        timeout=VERIFY_TIMEOUT,
        env={
            **os.environ,
            "PIP_DISABLE_PIP_VERSION_CHECK": "1",
            "PYTHONNOUSERSITE": "1",
        },
    )
    output = (proc.stdout or "") + (proc.stderr or "")
    return proc.returncode == 0, output


def install_missing_module(module: str | None) -> DependencyRepairResult:
    """Install a whitelisted package for a missing import module, then verify it."""
    result = DependencyRepairResult(module=module)
    requirement = requirement_for_module(module)
    if not module:
        result.message = "未检测到缺失模块"
        return result
    if not requirement:
        result.message = f"缺失模块 {module} 不在自动安装白名单中"
        return result

    result.attempted = True
    result.requirement = requirement

    with _install_lock:
        if _module_importable(module):
            result.installed = True
            result.message = f"模块 {module} 已可导入，无需安装"
            _append_requirement(requirement)
            return result

        env = {
            **os.environ,
            "PIP_DISABLE_PIP_VERSION_CHECK": "1",
            "PYTHONNOUSERSITE": "1",
        }
        try:
            proc = subprocess.run(
                [sys.executable, "-m", "pip", "install", requirement],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                timeout=INSTALL_TIMEOUT,
                env=env,
            )
        except subprocess.TimeoutExpired as exc:
            result.message = f"安装 {requirement} 超时"
            result.pip_output_tail = _tail((exc.stdout or "") + (exc.stderr or ""))
            return result
        except Exception as exc:
            result.message = f"安装 {requirement} 失败: {exc}"
            return result

        pip_output = (proc.stdout or "") + (proc.stderr or "")
        result.pip_output_tail = _tail(pip_output)
        if proc.returncode != 0:
            result.message = f"安装 {requirement} 失败，pip exit={proc.returncode}"
            return result

        try:
            verified, verify_output = _verify_import(module)
        except subprocess.TimeoutExpired:
            result.message = f"安装 {requirement} 后验证导入 {module} 超时"
            return result
        except Exception as exc:
            result.message = f"安装 {requirement} 后验证失败: {exc}"
            return result

        if not verified:
            result.message = f"安装 {requirement} 后仍无法导入 {module}"
            result.pip_output_tail = _tail(pip_output + "\n" + verify_output)
            return result

        _append_requirement(requirement)
        result.installed = True
        result.message = f"已安装依赖 {requirement} 并验证可导入 {module}"
        return result
