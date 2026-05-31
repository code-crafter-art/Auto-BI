# OmniData-Agent 工作流详细说明

## 一、整体架构概览

```
用户 (浏览器)
    │
    ├─ 登录 → 版本选择器 → /newjob
    │
    ▼
┌──────────────────────────────────────────────────────────┐
│  Frontend (Next.js 16 / React 19 / Tailwind CSS 4)       │
│                                                          │
│  ┌─────────────┐  ┌──────────────────┐  ┌─────────────┐ │
│  │ Workspace   │  │   PipelinePanel  │  │  Inspector  │ │
│  │ Panel       │  │                  │  │  Panel      │ │
│  │ (文件管理)   │  │  步骤进度条       │  │ (数据预览)   │ │
│  │             │  │  聊天消息列表     │  │             │ │
│  │  上传       │  │  技术详情(折叠)   │  │  图片预览   │ │
│  │  删除       │  │  输入框/提交      │  │  表格搜索   │ │
│  │  点击预览   │  │                  │  │  文件下载    │ │
│  └──────┬──────┘  └────────┬─────────┘  └──────┬──────┘ │
│         │                  │                     │        │
│         └──────────────────┼─────────────────────┘        │
│                     HTTP/SSE                              │
└────────────────────────────┼──────────────────────────────┘
                             │
▼ 后端分析流 (POST /api/omni/analyze/stream) ▼
                             │
┌──────────────────────────────────────────────────────────┐
│  FastAPI Backend (Python 3.13)                           │
│                                                          │
│  analyze_stream_generator()  ← 异步生成器 (SSE)          │
│  ┌────────────────────────────────────────────────────┐  │
│  │  Stage 1: Understand & Generate Code               │  │
│  │  ┌──────────────────────────────────────────────┐  │  │
│  │  │  1. 读取文件预览 (pandas nrows=200)          │  │  │
│  │  │  2. 构建 LLM Prompt (含数据结构+用户问题)     │  │  │
│  │  │  3. llm.stream() → 逐 token 推送 SSE          │  │  │
│  │  │  4. 正则提取 ```python 代码块                  │  │  │
│  │  │  5. 发送 stage 事件 (含代码)                  │  │  │
│  │  └──────────────────────────────────────────────┘  │  │
│  │                      ▼                              │  │
│  │  Stage 2: Execute                                  │  │
│  │  ┌──────────────────────────────────────────────┐  │  │
│  │  │  1. 提取可执行代码                            │  │  │
│  │  │  2. 注入 prologue (matplotlib中文+路径)       │  │  │
│  │  │  3. subprocess.Popen 执行                     │  │  │
│  │  │  4. 捕获 stdout / stderr / plots (base64)     │  │  │
│  │  │  5. 发送 stage 事件 (含图表+日志)              │  │  │
│  │  └──────────────────────────────────────────────┘  │  │
│  │                      ▼                              │  │
│  │  Stage 3: Report                                   │  │
│  │  ┌──────────────────────────────────────────────┐  │  │
│  │  │  1. 发送 type: "done"                        │  │  │
│  │  └──────────────────────────────────────────────┘  │  │
│  └────────────────────────────────────────────────────┘  │
│                                                          │
│  后台服务:                                                │
│  ┌────────────────┐  ┌──────────────────┐               │
│  │ code_sandbox   │  │  Cache Cleaner   │               │
│  │ (代码执行沙箱)  │  │  (60s间隔清理)    │               │
│  └────────────────┘  └──────────────────┘               │
└──────────────────────────────────────────────────────────┘
```

---

## 二、Agent 工作流详解

### 2.1 核心编排器

文件：`backend/routers/omni_data.py`

核心函数：`analyze_stream_generator()`

这是一个 **Python 异步生成器 (async generator)**，使用 `yield` 逐条推送 SSE 事件。**不是 LangGraph**，而是手写的线性流水线。前端通过 `fetch + ReadableStream` 逐行读取。

```python
async def analyze_stream_generator(req: AnalyzeRequest):
    """Agent 流式分析：Understand → Execute → Report"""
    try:
        llm = get_llm()  # 从 llm_setup.py 获取 ChatOpenAI 实例

        # ═══════════════════════════════════════════
        # Stage 0: 文件上下文准备
        # ═══════════════════════════════════════════
        file_contexts = []
        for fn in req.files:
            info = _read_file_preview(fn)   # pandas 读取前5行 + 列信息
            file_contexts.append(info)
        file_block = "\n\n---\n\n".join(file_contexts)

        # ═══════════════════════════════════════════
        # Stage 1: Understand & Generate Code
        # ═══════════════════════════════════════════
        yield _sse_message({
            "type": "status",
            "stage": "understand",
            "message": "📖 正在理解数据并生成分析代码..."
        })

        # 构建 LLM Prompt
        code_gen_prompt = f"""...{file_block}...{req.query}..."""

        # 流式调用 LLM
        collected = ""
        for chunk in llm.stream([
            {"role": "system", "content": "你是专业的数据科学顾问..."},
            {"role": "user", "content": code_gen_prompt}
        ]):
            text = getattr(chunk, 'content', str(chunk))
            if text:
                collected += text
                yield _sse_message({"type": "token", "text": text})

        # 提取代码块
        code_to_execute = extract_code_blocks(collected)
        yield _sse_message({
            "type": "stage",
            "stage": "understand",
            "content": collected,
            "executable_code": code_to_execute
        })

        # ═══════════════════════════════════════════
        # Stage 2: Execute
        # ═══════════════════════════════════════════
        yield _sse_message({
            "type": "status",
            "stage": "execute",
            "message": "⚡ 正在执行分析代码..."
        })

        exec_result = execute_code(code_to_execute)
        yield _sse_message({
            "type": "stage",
            "stage": "execute",
            "stdout": exec_result.get("stdout", ""),
            "stderr": exec_result.get("stderr", ""),
            "success": exec_result.get("success", False),
            "plots": exec_result.get("plots", []),
            "generated_files": exec_result.get("generated_files", []),
        })

        # ═══════════════════════════════════════════
        # Stage 3: Report
        # ═══════════════════════════════════════════
        yield _sse_message({"type": "done"})

    except Exception as e:
        yield _sse_message({"type": "error", "message": str(e)})
```

### 2.2 LLM Prompt 工程

```python
code_gen_prompt = f"""你是一个精通 Python 数据分析的数据科学家。
根据用户的数据和问题，先给出数据分析结果和业务洞察，
然后附上 Python 代码。

数据文件:
{file_block}

用户问题: {req.query}

数据文件路径:
{schema_block}

**重要环境说明：**
执行环境中已预定义以下变量：
  - `UPLOAD_DIR` — 数据文件所在目录（字符串）
  - `GENERATED_DIR` — 所有输出文件（CSV、图片等）必须保存到此目录
  - `plt` — matplotlib.pyplot 已导入并配置好 Agg 后端

**规则：**
1. 读取数据：使用 os.path.join(UPLOAD_DIR, "文件名.csv")
2. 保存图表：用 plt.savefig(os.path.join(GENERATED_DIR, "chart.png")) 或 plt.show()
3. 保存 CSV：用 df.to_csv(os.path.join(GENERATED_DIR, "result.csv"), index=False)
4. 禁止使用硬编码的绝对路径
5. 代码必须可独立运行
6. 可使用 pandas, numpy, scipy.stats, matplotlib, seaborn 等库

请按以下格式输出：
- 先输出数据分析结果和业务洞察（用户最关心的内容）
- 然后用 ```python 包裹完整的 Python 代码块"""
```

#### Prompt 设计要点

| 要素 | 目的 |
|------|------|
| 数据文件预览 | 让 LLM 知道数据结构、列名、类型 |
| 用户问题 | 分析目标 |
| 环境变量说明 | 告诉 LLM 正确的文件路径 |
| 代码规则 | 禁止硬编码路径、明确可用库 |
| 输出格式要求 | 分析结果在前，代码在后 |

### 2.3 代码执行沙箱

文件：`backend/services/code_sandbox.py`

#### 执行流程

```
用户代码
    │
    ▼
┌─ Prologue 注入 ──────────────────────────────────┐
│  os, sys, json, base64 导入                       │
│  UPLOAD_DIR / GENERATED_DIR 路径注入               │
│  matplotlib.use("Agg")                            │
│  注册 Noto Sans CJK SC 中文字体                    │
│  plt.rcParams 配置（font.sans-serif + unicode_minus）│
│  拦截 plt.savefig → 自动记录图表                   │
│  拦截 plt.show → 自动保存到 GENERATED_DIR          │
└──────────────────────┬───────────────────────────┘
                       │
                       ▼
┌─ 用户代码执行 ───────────────────────────────────┐
│  pandas/numpy/matplotlib 分析                     │
│  生成图表 / CSV                                   │
└──────────────────────┬───────────────────────────┘
                       │
                       ▼
┌─ Epilogue 收集 ──────────────────────────────────┐
│  扫描 _generated_plots → base64 编码              │
│  扫描 GENERATED_DIR → 文件列表                    │
│  输出 __OMNI_RESULT__:{"plots":[],"files":[]}     │
└──────────────────────────────────────────────────┘
```

#### Prologue 注入代码

```python
prologue = (
    "import os, sys, json, base64\n"
    f'GENERATED_DIR = {repr(GENERATED_DIR)}\n'
    f'UPLOAD_DIR = {repr(UPLOAD_DIR)}\n'
    'os.makedirs(GENERATED_DIR, exist_ok=True)\n'
    # Matplotlib + 中文字体配置
    'import matplotlib\n'
    'matplotlib.use("Agg")\n'
    'import matplotlib.pyplot as plt\n'
    'import matplotlib.font_manager as fm\n'
    '_cjk_font = os.path.join(matplotlib.get_data_path(), '
    '"fonts", "ttf", "NotoSansSC-Regular.otf")\n'
    'if os.path.exists(_cjk_font):\n'
    '    fm.fontManager.addfont(_cjk_font)\n'
    '    plt.rcParams["font.sans-serif"] = ["Noto Sans CJK SC"]\n'
    '    plt.rcParams["axes.unicode_minus"] = False\n'
    # 拦截 plt.savefig
    '_generated_plots = []\n'
    '_original_savefig = plt.savefig\n'
    'def _patched_savefig(fname, *args, **kwargs):\n'
    '    _original_savefig(fname, *args, **kwargs)\n'
    '    if fname.endswith(".png"):\n'
    '        _generated_plots.append(fname)\n'
    'plt.savefig = _patched_savefig\n'
    # 拦截 plt.show
    'def _patched_show():\n'
    '    fname = os.path.join(GENERATED_DIR, '
    f'f"plot_{len(_generated_plots)}.png")\n'
    '    plt.savefig(fname, dpi=150, bbox_inches="tight")\n'
    '    _generated_plots.append(fname)\n'
    'plt.show = _patched_show\n'
)

epilogue = (
    '\n# Collect results\n'
    'result = {"plots": [], "generated_files": []}\n'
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

full_code = prologue + "\n" + user_code + "\n" + epilogue
```

#### 执行参数

```python
proc = subprocess.Popen(
    [sys.executable, tmp_path],      # 使用当前 Python 解释器
    stdout=subprocess.PIPE,
    stderr=subprocess.PIPE,
    cwd=CACHE_DIR,                    # 工作目录 = 缓存根目录
    text=True,
    env={**os.environ, "PYTHONIOENCODING": "utf-8"},
)
stdout, stderr = proc.communicate(timeout=60)  # 超时 60s
```

---

## 三、SSE 事件流协议详解

### 3.1 事件格式

所有事件遵循 SSE (Server-Sent Events) 标准：

```
data: {"type": "status", "stage": "understand", "message": "📖 正在理解数据..."}\n\n
data: {"type": "token", "text": "## 分析结果"}\n\n
data: {"type": "token", "text": "\n\n- 数据概览"}\n\n
...
data: {"type": "stage", "stage": "understand", "content": "...", "executable_code": "..."}\n\n
data: {"type": "done"}\n\n
```

### 3.2 完整事件序列

```
时间线 ───────────────────────────────────────────────────→

用户点击 "分析"
    │
    ▼
[status] stage=understand  msg="📖 正在理解数据并生成分析代码..."
    │
    ▼  ← LLM 开始流式生成 (可能 5-15 秒)
[token] text="## 分析结果"
[token] text="\n\n### 数据概"
[token] text="览\n\n- 共"
[token] text="有 1000 行数据"
   ... (数十到数百个 token 事件)
[token] text="\n\n```python\nimport pandas"
[token] text=" as pd\n..."
   ...
[token] text="\n```"
    │
    ▼  ← LLM 流结束
[stage] stage=understand  content="完整文本..."  executable_code="...
import pandas as pd..."
    │
    ▼  ← 前端此时剥离代码块，只保留分析文本
[status] stage=execute  msg="⚡ 正在执行分析代码..."
    │
    ▼  ← 子进程执行 (可能 1-10 秒)
[stage] stage=execute  stdout="..."  stderr=""  success=true
                       plots=["iVBORw0KGgo...", "..."]  (base64 PNG)
    │
    ▼  ← 前端渲染图表
[status] stage=report  msg="📊 正在生成分析报告..."
    │
    ▼
[done]
```

### 3.3 前端事件处理

```typescript
// newjob/page.tsx - handleStreamEvent
const handleStreamEvent = useCallback((event: any) => {
  if (event.type === "status") {
    // 更新步骤进度条（电光紫旋转虚线环）
    // 更新状态文字（"📖 正在理解数据..."）
    setStageStatuses(prev => ({ ...prev, [event.stage]: "active" }));
    setStreamingStatus(event.message);
  }
  else if (event.type === "token") {
    // 逐 token 追加到最后的流式消息气泡
    // 用户看到文字实时出现
    appendStreamingToken(event.text);
  }
  else if (event.type === "stage") {
    if (event.executable_code) {
      // 1. 保存代码到技术详情面板
      setTechDetails(prev => ({ ...prev, code: event.executable_code }));
      // 2. 从流式消息中剥离 ```python...``` 代码块
      //    只保留分析结果文本
      stripCodeFromStreamingMessage();
    }
    if (event.plots) {
      // 渲染 base64 图表为 <img>
      renderPlots(event.plots);
    }
    if (event.stdout || event.stderr) {
      // 存储到技术详情面板
      setTechDetails(prev => ({ ...prev, stdout: event.stdout }));
    }
    // 标记步骤完成
    setStageStatuses(prev => ({ ...prev, [event.stage]: "done" }));
  }
  else if (event.type === "error") {
    // 显示具体错误原因
    addErrorMessage(`❌ ${event.message}`);
  }
  else if (event.type === "done") {
    setLoading(false);
  }
}, []);
```

---

## 四、前端渲染管线

### 4.1 消息类型与渲染

```typescript
// ChatMessage 类型
interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  type: "text" | "image" | "error";
  content: string;        // Markdown 文本 或 空字符串
  imageData?: string;     // base64 PNG data
}
```

```
用户消息 ─── 紫色渐变气泡 ─── MarkdownText 渲染
助手消息 ─── 白色气泡 ───── MarkdownText 渲染
                                   ├── ## 标题 → <h2>
                                   ├── - 列表  → <ul><li>
                                   ├── **加粗** → <strong>
                                   ├── `code`  → 行内代码
                                   └── ```代码块 → 深色背景代码块
图表消息 ─── 无边框图片 ──── <img src="base64">
错误消息 ─── 红色边框气泡 ── MarkdownText 渲染
```

### 4.2 技术详情面板结构

```
┌─ 技术详情 ▾ ────────────────────────────────┐  ← 默认折叠
│                                              │
│  分析过程                                     │
│  ┌──────────────────────────────────────────┐│
│  │ LLM 生成的完整原始文本（包括代码）          ││
│  └──────────────────────────────────────────┘│
│                                              │
│  生成代码                    [复制] [运行]    │
│  ┌──────────────────────────────────────────┐│
│  │ 可编辑的代码编辑器 (textarea)             ││
│  │ 深色背景 (slate-900)                    ││
│  └──────────────────────────────────────────┘│
│                                              │
│  执行输出                                     │
│  ┌──────────────────────────────────────────┐│
│  │ stdout 内容                               ││
│  └──────────────────────────────────────────┘│
│                                              │
│  错误输出                                     │
│  ┌──────────────────────────────────────────┐│
│  │ stderr 内容 (红色)                        ││
│  └──────────────────────────────────────────┘│
└──────────────────────────────────────────────┘
```

---

## 五、LLM 调用链路

```python
# llm_setup.py - 获取 LLM 实例
def get_llm():
    if not api_key:
        return MockLLM()  # 本地 mock，不依赖 API
    return ChatOpenAI(
        api_key=api_key,
        base_url=base_url,    # 任意 OpenAI 兼容 API
        model=model_name,     # DeepSeek / Qwen / GLM / GPT
        temperature=0.1,      # 低温度保证确定性
    )
```

### 支持的 LLM 提供商

| 提供商 | 默认模型 | 特点 |
|--------|----------|------|
| SiliconFlow | deepseek-ai/DeepSeek-V4-Flash | 高速稳定 |
| Zhipu AI | GLM-4.7-Flash | 免费但有频率限制 |
| 自定义 | 任意 | OpenAI 兼容 API 均可 |

### 流式调用 vs 非流式调用

```python
# 流式（实时输出）
for chunk in llm.stream([...]):
    yield _sse_message({"type": "token", "text": chunk.content})

# 非流式（备选，当 stream() 不支持时）
resp = llm.invoke([...])
yield _sse_message({"type": "token", "text": str(resp.content)})
```

---

## 六、缓存与文件管理

### 6.1 目录结构

```
/tmp/auto-bi-omni-cache/          ← 临时缓存根目录
  ├── uploaded/
  │   ├── sales_2024.csv
  │   ├── products.xlsx
  │   └── customers.db
  └── generated/
      ├── plot_0.png               ← matplotlib 生成的图表
      ├── plot_1.png
      └── analysis_result.csv
```

### 6.2 清理机制

```python
# 后台守护线程
def start_cleanup_thread(interval=60.0):
    def _loop():
        while True:
            time.sleep(interval)
            for dir in [UPLOAD_DIR, GENERATED_DIR]:
                for fname in os.listdir(dir):
                    fpath = os.path.join(dir, fname)
                    if time.time() - os.path.getmtime(fpath) > 300:  # 5分钟
                        os.remove(fpath)
    thread = threading.Thread(target=_loop, daemon=True)
    thread.start()
```

---

## 七、关键代码文件映射

```
用户操作                 前端组件                 后端 API                后端服务
─────────────────────────────────────────────────────────────────────────
上传文件    → WorkspacePanel  → POST /api/omni/upload   → code_sandbox (保存)
预览数据    → WorkspacePanel  → GET  /api/omni/preview  → pandas.read_csv(nrows=200)
提交分析    → PipelinePanel   → POST /api/omni/analyze/stream (SSE)
                                ├─ Stage 1 → llm.stream() → ChatOpenAI
                                ├─ Stage 2 → execute_code() → code_sandbox
                                └─ Stage 3 → done
查看图表    → InspectorPanel   → GET  /api/omni/generated/{file}
搜索数据    → InspectorPanel   ← 前端侧过滤 (已加载的数据)
删除文件    → WorkspacePanel  → DELETE /api/omni/files/{name}
执行代码    → 技术详情面板     → POST /api/omni/execute  → code_sandbox
```

---

## 八、与经典版的区别

| 特性 | 经典版 (/) | 新版 OmniData (/newjob) |
|------|-----------|------------------------|
| **智能体框架** | LangGraph (StateGraph) | 手写线性流水线 (async generator) |
| **数据源** | 数据库 (SQLite/MySQL) | 上传文件 (CSV/XLSX/SQLite) |
| **代码生成** | SQL | Python (pandas/matplotlib) |
| **输出** | ECharts 前端渲染图表 | matplotlib 生成 PNG 图片 |
| **流式** | 节点级 SSE | Token 级 SSE (实时逐字) |
| **界面** | 单栏对话 | 三栏可拖拽布局 |
| **缓存** | 无 | 5分钟自动清理 |
