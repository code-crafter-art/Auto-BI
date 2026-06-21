# 线上文件搜索与自动分析功能

> ⚠️ 实验功能：该能力依赖 Playwright、外部搜索引擎和网络环境，存在稳定性与合规性限制；公开仓库默认能力以根目录 README 为准。

## 功能概述

系统已集成基于 Playwright 的全网文件搜索与自动下载功能，支持：

- 🔍 **智能触发搜索**：用户提到"搜索"、"网上"、"下载"、"最新"、"财报"、"年报"等关键词时自动触发
- 📊 **支持文件类型**：PDF、CSV、Excel、JSON 等可分析数据文件
- 🤖 **端到端自动化**：搜索 → 下载 → 解析 → 分析，全程自动完成
- 🇨🇳 **国内搜索引擎**：基于百度搜索，国内访问稳定
- 📁 **透明集成**：下载的文件自动加入用户工作区，与本地上传文件使用方式完全一致

## 核心特性

### 1. 自动搜索触发

**触发关键词**：
```
搜索、网上、线上、下载、最新、最近
财报、年报、数据、报告、报表、统计
2024、2025、2026、2023
pdf、PDF、csv、CSV、excel、Excel
```

**特殊规则**：
- 用户未上传任何文件时，优先尝试线上搜索
- 搜索到文件后自动下载最相关的一个
- 下载成功后自动进行后续分析流程

### 2. 支持文件类型

| 类型 | 扩展名 | 处理方式 |
|------|--------|---------|
| **PDF** | `.pdf` | PyMuPDF 提取文本 + DeepSeek-OCR 扫描件识别 + 表格提取 |
| **CSV** | `.csv` | Pandas 直接读取分析 |
| **Excel** | `.xlsx`, `.xls`, `.ods` | Pandas 读取，支持多 Sheet |
| **JSON** | `.json` | 自动解析结构化数据 |

### 3. 新增 API 端点

#### 3.1 搜索线上文件
```http
POST /api/omni/search-files
Content-Type: application/json

{
    "query": "苹果公司2024年财报",
    "file_type": "pdf",      // 可选: pdf/csv/excel/json/None
    "max_results": 5
}
```

**响应**：
```json
{
    "success": true,
    "query": "苹果公司2024年财报",
    "count": 3,
    "files": [
        {
            "title": "Apple_2024_Annual_Report",
            "url": "https://example.com/report.pdf",
            "snippet": "2024财年年度报告...",
            "file_type": "pdf",
            "domain": "example.com"
        }
    ]
}
```

#### 3.2 下载指定文件
```http
POST /api/omni/download-file
Content-Type: application/json

{
    "url": "https://example.com/report.pdf"
}
```

#### 3.3 搜索并自动下载
```http
POST /api/omni/search-and-download
Content-Type: application/json

{
    "query": "2024年人工智能报告",
    "file_type": "pdf",
    "max_results": 3
}
```

## 代码结构

### 核心模块：`services/web_file_searcher.py`

```python
from services.web_file_searcher import WebFileSearcher, get_web_file_searcher

# 使用方式
searcher = get_web_file_searcher()

# 1. 搜索文件
files = searcher.search_files("2024年财报", file_type="pdf", max_results=5)

# 2. 下载文件
filename = searcher.download_file(file_url, user_upload_dir)

# 3. 一站式搜索并下载
downloaded = searcher.search_and_download(
    query="2024年财报",
    user_upload_dir="/path/to/upload",
    file_type="pdf",
    max_files=1
)
```

### 集成点：`routers/omni_data.py`

在 `analyze_stream_generator` 函数中，在文件上下文读取之前插入了搜索逻辑：

```python
# 判断是否需要线上搜索
need_online_search = (
    not selected_files  # 用户没传文件时优先考虑线上搜索
    or any(keyword in req.query for keyword in ONLINE_SEARCH_KEYWORDS)
)

if need_online_search:
    searcher = get_web_file_searcher()
    files = searcher.search_files(req.query, file_type=target_type)
    if files:
        downloaded_name = searcher.download_file(files[0]['url'], upload_dir)
        selected_files.append(downloaded_name)
```

## 安装依赖

```bash
# 安装 Python 包
pip install playwright beautifulsoup4

# 安装浏览器二进制
playwright install chromium
```

**注意**：Playwright 会自动下载 Chromium 浏览器（约 150MB），确保服务器有足够磁盘空间。

## 测试方法

### 运行测试脚本
```bash
cd backend
python test_web_search.py
```

### 测试项说明
1. ✅ 文件类型识别
2. ✅ 安全文件名生成
3. ✅ 基础搜索功能
4. ✅ 搜索并下载功能

## 使用示例

### 示例 1：搜索最新财报
```
用户：分析一下苹果公司2024年的财报
系统：
  🔍 正在全网搜索相关数据文件...
  ✅ 找到 3 个相关文件，正在下载最相关的...
  📥 已下载: Apple-2024-Annual-Report.pdf
  📊 正在分析...
```

### 示例 2：明确要求搜索
```
用户：搜索最新的行业报告pdf并分析
系统：
  🔍 正在全网搜索相关数据文件...
  ✅ 找到 5 个相关文件，正在下载最相关的...
  📥 已下载: 2024-Industry-Report.pdf
  🔍 正在读取文件结构...
```

### 示例 3：无需上传文件直接提问
```
用户：分析一下2024年新能源汽车的销量数据
系统：
  🔍 正在全网搜索相关数据文件...
  ✅ 找到 4 个相关文件，正在下载最相关的...
  📥 已下载: 2024_NEV_Sales.csv
  📊 正在生成分析...
```

## 故障排查

### 问题 1：Playwright 未安装
```
报错: "playwright install chromium" 未执行
解决:
  playwright install chromium
  # 或者在代码中自动安装:
  # from playwright.__main__ import main
  # main(['install', 'chromium'])
```

### 问题 2：搜索结果为空
**可能原因**：
- 百度搜索反爬机制拦截
- 网络连接问题
- 搜索关键词过于宽泛

**解决方法**：
1. 检查网络连接
2. 使用更具体的搜索词
3. 考虑添加代理支持

### 问题 3：文件下载失败
**可能原因**：
- 网站反爬机制
- 链接已失效
- 文件过大或格式不支持

**解决方法**：
1. 系统会自动尝试下载多个备选文件
2. 用户可以手动上传文件后再分析

## 性能优化

### 1. 缓存机制
```python
# 待实现：相同 URL 的文件只下载一次
cache_key = hashlib.md5(url.encode()).hexdigest()
cache_path = f"/tmp/cache/{cache_key}.ext"
if os.path.exists(cache_path):
    return cache_path
```

### 2. 并发限制
- 每次最多下载 3 个文件
- 单个文件超时 60 秒
- 大文件流式下载避免内存溢出

### 3. 失败重试
```python
# 待实现：下载失败自动重试
for attempt in range(3):
    try:
        return download_file(url)
    except:
        time.sleep(1)
```

## 未来优化方向

- [ ] 支持更多搜索引擎（必应、搜狗）
- [ ] 结果质量评分与排序优化
- [ ] 文件内容预览与用户选择
- [ ] 多文件合并对比分析
- [ ] 下载进度实时反馈
- [ ] 文件缓存与重复利用
- [ ] 代理 IP 池支持（应对反爬）
- [ ] 用户反馈与结果点赞/踩机制

## 注意事项

1. **版权合规**：本功能仅搜索公开可下载的文件，请确保使用合规
2. **使用限制**：避免高频请求触发搜索引擎反爬机制
3. **文件安全**：下载的文件会进行扩展名白名单校验，不支持可执行文件
4. **大小限制**：单个文件建议不超过 50MB，避免超时或内存问题
