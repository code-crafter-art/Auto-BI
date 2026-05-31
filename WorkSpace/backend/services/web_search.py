import logging
import signal
import threading

logger = logging.getLogger(__name__)

# 搜索超时时间（秒）— 此服务器访问外网受限，搜不到就快速跳过
SEARCH_TIMEOUT = 5


def _do_search(query: str, max_results: int) -> list:
    """实际执行搜索（在独立线程中运行）"""
    from ddgs import DDGS
    ddgs = DDGS()
    return list(ddgs.text(query, max_results=max_results))


def web_search(query: str, max_results: int = 5) -> str:
    """通过 DuckDuckGo 搜索网页，超时则快速跳过。"""
    results = []
    exception = None
    done = threading.Event()

    def worker():
        nonlocal results, exception
        try:
            results = _do_search(query, max_results)
        except Exception as e:
            exception = e
        finally:
            done.set()

    t = threading.Thread(target=worker, daemon=True)
    t.start()

    if not done.wait(timeout=SEARCH_TIMEOUT):
        logger.warning(f"  [WebSearch] ⏱️ 搜索超时 ({SEARCH_TIMEOUT}s)")
        return ""

    if exception:
        logger.warning(f"  [WebSearch] 搜索失败: {exception}")
        return ""

    if not results:
        return ""

    lines = ["【网络搜索结果】:\n"]
    for i, r in enumerate(results, 1):
        title = r.get("title", "").strip()
        body = r.get("body", "").strip()
        href = r.get("href", "") or r.get("link", "")
        if title or body:
            lines.append(f"{i}. **{title}**")
            if body:
                lines.append(f"   {body[:300]}")
            if href:
                lines.append(f"   来源: {href}")
            lines.append("")

    return "\n".join(lines)
