# PDF OCR 与表格提取功能说明

> ⚠️ 实验功能：该能力依赖 DeepSeek-OCR / PDF 解析相关额外配置，不属于默认开箱即用能力；公开仓库默认能力以根目录 README 为准。

## 概述

系统已集成 DeepSeek-OCR 支持，可处理以下类型的 PDF 文件：
- **文本型 PDF**：使用 PyMuPDF 直接提取文本和表格
- **扫描件/图片型 PDF**：使用 DeepSeek-OCR API 进行光学字符识别并提取表格

## 前置条件

1. 已配置 `LLM_API_KEY`（硅基流动 API Key）
2. API Key 有权限调用 `deepseek-ai/DeepSeek-OCR` 模型
3. 已安装依赖：`pip install requests pymupdf`

## 功能特性

### 1. 自动 OCR 检测
- 上传 PDF 时自动检测是否为扫描件
- 如果文本提取为空，自动使用 DeepSeek-OCR 进行处理
- 在文件预览中显示是否使用了 OCR 和检测到的表格数量

### 2. 表格自动提取
- 文本型 PDF：使用 PyMuPDF 的 `find_tables()` 方法
- 扫描型 PDF：使用 DeepSeek-OCR 识别表格结构
- 每个表格包含：页码、列名、数据行、Markdown 格式

### 3. 专门的 API 端点

#### 提取 PDF 表格
```http
POST /api/omni/extract-tables
Content-Type: application/json

{
  "filename": "document.pdf",
  "max_pages": 30,
  "use_ocr": null  // null=自动, true=强制OCR, false=不使用OCR
}
```

响应示例：
```json
{
  "success": true,
  "filename": "document.pdf",
  "page_count": 15,
  "pages_read": 15,
  "table_count": 3,
  "used_ocr": true,
  "tables": [
    {
      "page": 2,
      "table_index": 0,
      "headers": ["日期", "销售额", "利润"],
      "data": [
        ["2024-01", "10000", "2000"],
        ["2024-02", "12000", "2400"]
      ],
      "markdown": "| 日期   | 销售额 | 利润 |\n|--------|--------|------|\n| 2024-01 | 10000  | 2000 |"
    }
  ],
  "message": "成功提取 3 个表格"
}
```

## 在 Agent 分析代码中使用

### 方式 1：直接访问预提取的表格

在文件上下文中已经包含表格信息，可以直接使用：

```python
# 读取 PDF
doc = load_pdf("report.pdf")
print(f"总页数: {doc['page_count']}")
print(f"检测到 {doc['table_count']} 个表格")

# 处理第一个表格
if doc['tables']:
    table = doc['tables'][0]
    df = pd.DataFrame(table['data'], columns=table['headers'])
    print(df.describe())
```

### 方式 2：专门的表格分析

```python
import pandas as pd

doc = load_pdf("financial_report.pdf")

# 遍历所有表格
for idx, table in enumerate(doc['tables']):
    print(f"\n=== 表格 {idx+1} (第 {table['page']} 页) ===")
    df = pd.DataFrame(table['data'], columns=table['headers'])
    print(f"形状: {df.shape}")
    print(df.head())

    # 生成图表
    import matplotlib.pyplot as plt
    if len(df.columns) >= 2:
        plt.figure(figsize=(10, 6))
        # 假设第一列是标签，第二列是数值
        x_col = df.columns[0]
        y_col = df.columns[1]
        df.plot(kind='bar', x=x_col, y=y_col)
        plt.title(f'表格 {idx+1}: {y_col} 对比')
        plt.xticks(rotation=45)
        plt.tight_layout()
        plt.savefig(os.path.join(GENERATED_DIR, f'table_{idx+1}.png'))
```

## 沙箱环境限制

⚠️ **注意**：由于 Python 沙箱的安全限制：
- 沙箱内部无法直接调用外部 API（包括 OCR API）
- OCR 处理在沙箱外部完成，结果通过 `load_pdf()` 返回
- 如果需要对特定页面进行 OCR，先使用 `extract-tables` API 端点

## 常见问题

### Q: 为什么扫描件识别不准确？
A: DeepSeek-OCR 的识别准确率取决于：
- PDF 的扫描分辨率（建议 300 DPI 以上）
- 表格线条是否清晰
- 字体大小和对比度

### Q: 可以处理多少页？
A: 默认最多 30 页，可以通过 `max_pages` 参数调整

### Q: 表格提取失败怎么办？
A: 
1. 尝试强制使用 OCR：`use_ocr: true`
2. 检查 PDF 是否是纯图片（无内嵌文本）
3. 尝试提高 PDF 分辨率后重新上传

### Q: OCR 调用超时？
A: 
- 减少 `max_pages` 数量
- 检查网络连接
- 大文件建议分批处理

## 更新日志

### v1.0 (2024-01-xx)
- 集成 DeepSeek-OCR API
- 支持自动 OCR 检测
- 支持文本型和扫描型 PDF 表格提取
- 添加 `/extract-tables` API 端点
- 扩展 `load_pdf()` 函数返回表格数据
