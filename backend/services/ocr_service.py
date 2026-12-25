"""
OCR Service using PaddleOCR-VL-1.5 via SiliconFlow API.
Provides PDF OCR and table extraction capabilities.
"""
import base64
import io
import json
import logging
import os
import tempfile
from typing import Any, Dict, List, Optional

import requests
from config import settings

logger = logging.getLogger(__name__)

# OCR 模型配置
OCR_MODEL_NAME = "PaddlePaddle/PaddleOCR-VL-1.5"
OCR_API_TIMEOUT = 120  # seconds

# 支持的图片格式
SUPPORTED_IMAGE_FORMATS = {".png", ".jpg", ".jpeg", ".bmp", ".tiff", ".tif"}


class OCRService:
    """OCR 服务封装 — 独立配置，默认走硅基流动"""

    def __init__(self):
        # OCR 使用独立配置：优先 OCR_API_KEY/OCR_BASE_URL，回退到 LLM 配置
        self.api_key = (settings.OCR_API_KEY or settings.LLM_API_KEY).strip()
        self.base_url = (settings.OCR_BASE_URL or "https://api.siliconflow.cn/v1").rstrip("/")
        self.model = OCR_MODEL_NAME
        self._available = self._check_availability()

    def _check_availability(self) -> bool:
        """检查 OCR 服务是否可用"""
        if not self.api_key or self.api_key in {"your_api_key_here", "your_llm_api_key_here", "sk-your-deepseek-api-key-here", ""}:
            logger.warning("⚠️ OCR 服务不可用: 未配置 OCR_API_KEY 或 LLM_API_KEY")
            return False
        return True

    @property
    def available(self) -> bool:
        return self._available

    def _encode_image(self, image_path: str) -> str:
        """将图片编码为 base64"""
        with open(image_path, "rb") as f:
            return base64.b64encode(f.read()).decode("utf-8")

    def _encode_image_bytes(self, image_bytes: bytes) -> str:
        """将图片字节编码为 base64"""
        return base64.b64encode(image_bytes).decode("utf-8")

    def _call_ocr_api(self, base64_image: str, prompt: Optional[str] = None) -> Dict[str, Any]:
        """调用 PaddleOCR-VL-1.5 API"""
        if not self._available:
            raise RuntimeError("OCR 服务不可用: 未配置 API Key")

        url = f"{self.base_url}/chat/completions"
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }

        if prompt is None:
            prompt = "请精确识别并提取这张图片中的所有文本内容。如果有表格，请保持表格的行列结构。"

        payload = {
            "model": self.model,
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": prompt},
                        {
                            "type": "image_url",
                            "image_url": {"url": f"data:image/png;base64,{base64_image}"},
                        },
                    ],
                }
            ],
            "max_tokens": 4096,
            "temperature": 0.1,
        }

        try:
            response = requests.post(url, headers=headers, json=payload, timeout=OCR_API_TIMEOUT)
            response.raise_for_status()
            result = response.json()
            return result
        except requests.exceptions.RequestException as e:
            logger.error(f"OCR API 调用失败: {e}")
            raise RuntimeError(f"OCR API 调用失败: {e}") from e

    def extract_text_from_image(self, image_path: str, prompt: Optional[str] = None) -> str:
        """从图片文件中提取文本"""
        if not os.path.exists(image_path):
            raise FileNotFoundError(f"图片文件不存在: {image_path}")

        base64_image = self._encode_image(image_path)
        result = self._call_ocr_api(base64_image, prompt)

        try:
            text = result["choices"][0]["message"]["content"]
            return text
        except (KeyError, IndexError) as e:
            logger.error(f"OCR 响应解析失败: {e}, 响应: {result}")
            raise RuntimeError(f"OCR 响应解析失败: {e}") from e

    def extract_text_from_image_bytes(self, image_bytes: bytes, prompt: Optional[str] = None) -> str:
        """从图片字节中提取文本"""
        base64_image = self._encode_image_bytes(image_bytes)
        result = self._call_ocr_api(base64_image, prompt)

        try:
            text = result["choices"][0]["message"]["content"]
            return text
        except (KeyError, IndexError) as e:
            logger.error(f"OCR 响应解析失败: {e}, 响应: {result}")
            raise RuntimeError(f"OCR 响应解析失败: {e}") from e

    def extract_pdf_with_ocr(self, pdf_path: str, max_pages: int = 30) -> Dict[str, Any]:
        """
        使用 OCR 提取扫描版 PDF 的文本和表格

        返回:
            {
                "text": str,  # 合并的全文本
                "page_count": int,
                "pages_read": int,
                "pages": [{"page_num": int, "text": str, "tables": list}],
                "truncated": bool,
                "engine": "PaddleOCR-VL-1.5",
            }
        """
        try:
            import fitz  # PyMuPDF
        except ImportError:
            raise RuntimeError("需要安装 PyMuPDF: pip install pymupdf")

        doc = fitz.open(pdf_path)
        try:
            page_count = doc.page_count
            pages_to_read = min(max_pages, page_count)
            truncated = page_count > max_pages

            pages_result = []
            all_text = []

            for page_index in range(pages_to_read):
                logger.info(f"[OCR] 正在处理第 {page_index + 1}/{pages_to_read} 页")
                page = doc.load_page(page_index)

                # 将 PDF 页面渲染为图片
                pix = page.get_pixmap(matrix=fitz.Matrix(2, 2))  # 2x 缩放提高识别率
                image_bytes = pix.tobytes("png")

                # 调用 OCR API，特别提示提取表格
                prompt = """请精确识别这张 PDF 页面中的所有内容，特别注意表格结构。
对于表格，请按以下格式输出：

--- TABLE START ---
表头: [列名1, 列名2, ...]
数据:
[行1数据1] | [行1数据2] | ...
[行2数据1] | [行2数据2] | ...
--- TABLE END ---

其他文本按正常顺序输出。保持原有的排版和结构。"""

                try:
                    page_text = self.extract_text_from_image_bytes(image_bytes, prompt)
                except Exception as e:
                    logger.warning(f"OCR 处理第 {page_index + 1} 页失败: {e}")
                    page_text = f"[OCR 处理失败: {e}]"

                pages_result.append({
                    "page_num": page_index + 1,
                    "text": page_text,
                    "tables": self._parse_tables_from_ocr_text(page_text),
                })
                all_text.append(page_text)

            return {
                "text": "\n\n".join(all_text),
                "page_count": page_count,
                "pages_read": pages_to_read,
                "pages": pages_result,
                "truncated": truncated,
                "engine": "PaddleOCR-VL-1.5",
            }
        finally:
            doc.close()

    def _parse_tables_from_ocr_text(self, ocr_text: str) -> List[List[List[str]]]:
        """
        从 OCR 输出中解析表格
        返回: [表格1, 表格2, ...]，每个表格是 [[行1列1, 行1列2, ...], [行2列1, ...]]
        """
        tables = []
        import re

        # 查找 TABLE START ... TABLE END 块
        table_pattern = r"--- TABLE START ---(.*?)--- TABLE END ---"
        matches = re.findall(table_pattern, ocr_text, re.DOTALL)

        for match in matches:
            table_content = match.strip()
            rows = []

            # 解析表头和数据
            header_match = re.search(r"表头:\s*\[(.*?)\]", table_content)
            data_match = re.search(r"数据:(.*?)$", table_content, re.DOTALL)

            if header_match:
                # 解析表头
                header_text = header_match.group(1)
                headers = [h.strip().strip('"\'') for h in re.split(r',\s*', header_text)]
                rows.append(headers)

            if data_match:
                data_text = data_match.group(1).strip()
                # 解析数据行（按 | 分隔）
                for line in data_text.split("\n"):
                    line = line.strip()
                    if not line or line.startswith(("[", "】", "】")):
                        continue
                    # 按 | 分割（忽略前导和尾部的 |）
                    cells = [c.strip() for c in line.strip("|").split("|")]
                    if cells and any(c for c in cells):
                        rows.append(cells)

            if rows:
                tables.append(rows)

        return tables

    def extract_tables_from_pdf(self, pdf_path: str, max_pages: int = 30) -> Dict[str, Any]:
        """
        专门提取 PDF 中的表格（优先尝试文本提取，失败则使用 OCR）
        """
        # 首先尝试使用 PyMuPDF 直接提取表格（文本型 PDF）
        try:
            import fitz
            doc = fitz.open(pdf_path)

            all_tables = []
            page_count = doc.page_count
            pages_to_read = min(max_pages, page_count)

            for page_index in range(pages_to_read):
                page = doc.load_page(page_index)
                # 尝试提取表格
                tables = page.find_tables()
                if tables and tables.tables:
                    for table_idx, table in enumerate(tables.tables):
                        try:
                            df = table.to_pandas()
                            all_tables.append({
                                "page_num": page_index + 1,
                                "table_index": table_idx,
                                "headers": df.columns.tolist(),
                                "data": df.values.tolist(),
                                "html": df.to_html(index=False),
                                "markdown": df.to_markdown(index=False),
                            })
                        except Exception as e:
                            logger.warning(f"表格转换失败: {e}")

            doc.close()

            if all_tables:
                return {
                    "tables": all_tables,
                    "table_count": len(all_tables),
                    "page_count": page_count,
                    "pages_read": pages_to_read,
                    "engine": "PyMuPDF-Table",
                    "used_ocr": False,
                }
        except Exception as e:
            logger.warning(f"PyMuPDF 表格提取失败，尝试 OCR 方式: {e}")

        # 如果 PyMuPDF 提取失败或没有找到表格，使用 OCR
        if self._available:
            ocr_result = self.extract_pdf_with_ocr(pdf_path, max_pages)
            ocr_tables = []
            for page in ocr_result["pages"]:
                for idx, table in enumerate(page["tables"]):
                    if table:
                        headers = table[0] if table else []
                        data = table[1:] if len(table) > 1 else []
                        ocr_tables.append({
                            "page_num": page["page_num"],
                            "table_index": idx,
                            "headers": headers,
                            "data": data,
                            "markdown": "\n".join(["|".join(row) for row in table]),
                        })

            return {
                "tables": ocr_tables,
                "table_count": len(ocr_tables),
                "page_count": ocr_result["page_count"],
                "pages_read": ocr_result["pages_read"],
                "engine": "PaddleOCR-VL-1.5",
                "used_ocr": True,
                "full_text": ocr_result["text"],
            }

        return {
            "tables": [],
            "table_count": 0,
            "page_count": 0,
            "pages_read": 0,
            "engine": None,
            "used_ocr": False,
            "error": "OCR 服务不可用，且无法使用文本方式提取表格",
        }


# 单例实例
ocr_service = OCRService()
