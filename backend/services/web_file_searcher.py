"""
基于 Playwright 的国内网页文件搜索下载器
支持：百度搜索、PDF/CSV/Excel 文件识别和下载
"""
import os
import time
import re
import requests
import hashlib
from urllib.parse import unquote, urlparse
from typing import List, Dict, Optional

# 支持的文件类型
SUPPORTED_EXTENSIONS = {
    'pdf': ['.pdf'],
    'csv': ['.csv'],
    'excel': ['.xlsx', '.xls', '.ods'],
    'json': ['.json'],
}

ALL_SUPPORTED_EXTENSIONS = [ext for exts in SUPPORTED_EXTENSIONS.values() for ext in exts]


class WebFileSearcher:
    """网页文件搜索下载器"""

    def __init__(self, cache_dir: str = "/tmp/auto-bi-downloads"):
        self.cache_dir = cache_dir
        os.makedirs(cache_dir, exist_ok=True)
        self._playwright_available = self._check_playwright()

    def _check_playwright(self) -> bool:
        """检查 Playwright 是否可用"""
        try:
            from playwright.sync_api import sync_playwright
            return True
        except ImportError:
            return False

    def _get_file_type(self, url: str) -> str:
        """判断文件类型"""
        path = urlparse(url).path.lower()
        for file_type, exts in SUPPORTED_EXTENSIONS.items():
            for ext in exts:
                if path.endswith(ext):
                    return file_type
        return 'unknown'

    def _is_supported_file(self, url: str) -> bool:
        """检查是否是支持的文件类型"""
        path = urlparse(url).path.lower()
        return any(path.endswith(ext) for ext in ALL_SUPPORTED_EXTENSIONS)

    def _safe_filename(self, url: str) -> str:
        """生成安全的文件名"""
        path = unquote(urlparse(url).path)
        filename = os.path.basename(path)

        # 如果文件名不合法，用 hash 生成
        if not filename or len(filename) > 100 or '.' not in filename:
            url_hash = hashlib.md5(url.encode()).hexdigest()[:8]
            ext = self._get_file_type(url)
            filename = f"download_{int(time.time())}_{url_hash}.{ext}"

        # 清理非法字符
        filename = re.sub(r'[<>:"/\\|?*]', '_', filename)
        return filename

    def search_files(self, query: str, file_type: str = None, max_results: int = 5) -> List[Dict]:
        """
        搜索可分析的文件

        Args:
            query: 搜索关键词
            file_type: 指定文件类型 (pdf/csv/excel/json)，None 表示全部
            max_results: 返回结果数量

        Returns:
            文件信息列表
        """
        if not self._playwright_available:
            return self._search_with_requests(query, file_type, max_results)

        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            return self._search_with_requests(query, file_type, max_results)

        # 使用 Playwright 搜索
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            context = browser.new_context(
                user_agent="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36"
            )
            page = context.new_page()

            # 构造搜索词
            search_query = query
            if file_type:
                search_query = f"{query} filetype:{file_type}"

            # 百度搜索
            search_url = f"https://www.baidu.com/s?wd={search_query}"
            page.goto(search_url)
            page.wait_for_load_state("networkidle", timeout=5000)
            time.sleep(1)

            results = []
            seen_urls = set()

            # 提取搜索结果
            items = page.query_selector_all(".result, .c-result")
            for item in items[:max_results * 2]:
                try:
                    link = item.query_selector("h3 a, h3.title a")
                    if not link:
                        continue

                    title = link.inner_text().strip()
                    url = link.get_attribute("href") or ""

                    if not url or url in seen_urls:
                        continue

                    # 获取真实链接
                    try:
                        # 先尝试从百度跳转获取真实链接
                        response = page.request.get(url, max_redirects=5, timeout=5000)
                        real_url = response.url
                    except:
                        real_url = url

                    # 检查是否是支持的文件类型
                    detected_type = self._get_file_type(real_url)

                    # 也检查 title 中是否有文件类型标识
                    if detected_type == 'unknown':
                        for ext_type, exts in SUPPORTED_EXTENSIONS.items():
                            type_name = ext_type.upper()
                            if type_name in title:
                                detected_type = ext_type
                                break

                    # 如果指定了类型，过滤
                    if file_type and detected_type != file_type:
                        continue

                    # 提取摘要
                    try:
                        snippet_elem = item.query_selector(".c-abstract, .content")
                        snippet = snippet_elem.inner_text().strip()[:300] if snippet_elem else ""
                    except:
                        snippet = ""

                    results.append({
                        "title": title,
                        "url": real_url,
                        "snippet": snippet,
                        "file_type": detected_type,
                        "domain": urlparse(real_url).netloc
                    })
                    seen_urls.add(real_url)

                    if len(results) >= max_results:
                        break
                except Exception as e:
                    continue

            browser.close()
            return results

    def _search_with_requests(self, query: str, file_type: str = None, max_results: int = 5) -> List[Dict]:
        """备用方案：使用 requests + BeautifulSoup 搜索"""
        headers = {
            "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36"
        }

        search_query = query
        if file_type:
            search_query = f"{query} filetype:{file_type}"

        url = f"https://www.baidu.com/s?wd={search_query}"

        try:
            response = requests.get(url, headers=headers, timeout=10)
            from bs4 import BeautifulSoup
            soup = BeautifulSoup(response.text, 'html.parser')

            results = []
            for item in soup.select(".result, .c-result")[:max_results * 2]:
                link = item.select_one("h3 a")
                if not link:
                    continue

                title = link.get_text().strip()
                href = link.get("href", "")

                detected_type = self._get_file_type(href)

                results.append({
                    "title": title,
                    "url": href,
                    "snippet": item.get_text().strip()[:200],
                    "file_type": detected_type,
                    "domain": urlparse(href).netloc
                })

                if len(results) >= max_results:
                    break

            return results
        except Exception as e:
            print(f"搜索失败: {e}")
            return []

    def download_file(self, url: str, user_upload_dir: str) -> Optional[str]:
        """
        下载文件到用户上传目录

        Args:
            url: 文件URL
            user_upload_dir: 用户上传目录路径

        Returns:
            成功返回文件名，失败返回 None
        """
        try:
            headers = {
                "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36",
                "Accept": "*/*"
            }

            # 流式下载，支持大文件
            response = requests.get(url, headers=headers, timeout=60, stream=True)
            response.raise_for_status()

            # 生成文件名
            filename = self._safe_filename(url)
            save_path = os.path.join(user_upload_dir, filename)

            # 保存文件
            total_size = 0
            with open(save_path, 'wb') as f:
                for chunk in response.iter_content(chunk_size=8192):
                    if chunk:
                        f.write(chunk)
                        total_size += len(chunk)

            # 验证文件
            if not os.path.exists(save_path) or os.path.getsize(save_path) < 100:
                os.remove(save_path) if os.path.exists(save_path) else None
                return None

            print(f"[WebFileSearcher] 下载成功: {filename}, 大小: {total_size/1024:.1f}KB")
            return filename

        except Exception as e:
            print(f"[WebFileSearcher] 下载失败 {url}: {e}")
            return None

    def search_and_download(self, query: str, user_upload_dir: str,
                           file_type: str = None, max_files: int = 1) -> List[str]:
        """
        搜索并下载文件（一站式方法）

        Args:
            query: 搜索关键词
            user_upload_dir: 用户上传目录
            file_type: 指定文件类型
            max_files: 下载文件数量

        Returns:
            下载成功的文件名列表
        """
        print(f"[WebFileSearcher] 正在搜索: {query}")
        files = self.search_files(query, file_type=file_type, max_results=max_files * 2)

        if not files:
            print(f"[WebFileSearcher] 未找到相关文件")
            return []

        print(f"[WebFileSearcher] 找到 {len(files)} 个相关文件，开始下载...")

        downloaded = []
        for file_info in files[:max_files]:
            filename = self.download_file(file_info['url'], user_upload_dir)
            if filename:
                downloaded.append(filename)
                print(f"[WebFileSearcher] ✓ {file_info['title']} -> {filename}")

        return downloaded


# 单例实例
_searcher = None

def get_web_file_searcher() -> WebFileSearcher:
    """获取搜索器单例"""
    global _searcher
    if _searcher is None:
        _searcher = WebFileSearcher()
    return _searcher
