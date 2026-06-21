"""
网络搜索模块 - 支持多种搜索引擎（自动降级）
"""
import logging
import requests
from urllib.parse import urlparse
from typing import List, Dict

logger = logging.getLogger(__name__)

# 搜索超时时间（秒）
SEARCH_TIMEOUT = 15


def _bing_search(query: str, max_results: int = 5) -> List[Dict]:
    """使用必应搜索（限制较宽松）"""
    headers = {
        "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
    }

    url = f"https://cn.bing.com/search?q={query}"

    try:
        response = requests.get(url, headers=headers, timeout=SEARCH_TIMEOUT)
        response.encoding = 'utf-8'

        from bs4 import BeautifulSoup
        soup = BeautifulSoup(response.text, 'html.parser')

        results = []
        seen_urls = set()

        # 必应搜索结果选择器
        for item in soup.select(".b_algo, .b_caption")[:max_results * 2]:
            try:
                link = item.select_one("h2 a")
                if not link:
                    continue

                title = link.get_text().strip()
                href = link.get("href", "")

                if not href or href in seen_urls:
                    continue
                seen_urls.add(href)

                # 提取摘要
                snippet = ""
                try:
                    snippet_elem = item.select_one(".b_caption p, p")
                    if snippet_elem:
                        snippet = snippet_elem.get_text().strip()
                except:
                    pass

                results.append({
                    "title": title,
                    "body": snippet,
                    "href": href,
                    "source": urlparse(href).netloc
                })

                if len(results) >= max_results:
                    break

            except Exception as e:
                continue

        return results

    except Exception as e:
        logger.debug(f"[WebSearch] 必应搜索失败: {e}")
        return []


def _ddg_search(query: str, max_results: int = 5) -> List[Dict]:
    """使用 DuckDuckGo 搜索（备用）"""
    try:
        from ddgs import DDGS
        ddgs = DDGS()
        results = list(ddgs.text(query, max_results=max_results))
        # 统一字段格式
        for r in results:
            if 'body' not in r and 'text' in r:
                r['body'] = r['text']
            if 'href' not in r and 'url' in r:
                r['href'] = r['url']
        return results
    except Exception as e:
        logger.debug(f"[WebSearch] DDG 搜索失败: {e}")
        return []


def web_search(query: str, max_results: int = 5) -> str:
    """
    网络搜索（自动尝试多个搜索引擎）

    Args:
        query: 搜索关键词
        max_results: 返回结果数量

    Returns:
        格式化的搜索结果文本
    """
    results = []
    search_engines = [
        ("必应", _bing_search),
        ("DDG", _ddg_search),
    ]

    for name, search_func in search_engines:
        logger.debug(f"  [WebSearch] 尝试 {name} 搜索...")
        results = search_func(query, max_results=max_results)
        if results:
            logger.info(f"  [WebSearch] ✅ {name} 搜索成功，返回 {len(results)} 条结果")
            break
        else:
            logger.debug(f"  [WebSearch] {name} 搜索无结果")

    if not results:
        logger.warning(f"  [WebSearch] ⚠️  所有搜索引擎均未返回结果")
        return ""

    lines = ["【网络搜索结果】:\n"]
    for i, r in enumerate(results, 1):
        title = r.get("title", "").strip()
        body = r.get("body", "").strip()
        href = r.get("href", "")
        source = r.get("source", "")

        if title or body:
            lines.append(f"{i}. **{title}**")
            if body:
                lines.append(f"   {body[:300]}")
            if source:
                lines.append(f"   来源: {source}")
            lines.append("")

    return "\n".join(lines)


# 测试
if __name__ == "__main__":
    logging.basicConfig(level=logging.DEBUG)
    result = web_search("2024年中国GDP数据", max_results=3)
    print(result)
