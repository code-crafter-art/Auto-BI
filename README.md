# Auto-BI v3.1 — 智能业务数据分析工作站

基于 **LangGraph 1.0+ · DuckDB · SQLGlot · Hybrid RAG · FastMCP · Next.js 16** 构建的开源 Agentic BI 工作站。面向企业级数仓分析与本地业务文件探索，强调**口径可治理、查询可校验、执行可隔离、过程可追踪**，并采用 **Atelier + Sapphire Precision** 极简工作台界面。

> **架构原则**：**预览在本地浏览器（零上传省服务器），AI 与 Python 沙箱执行在云端（AST + 运行时路径围栏加固）。**

---

## 核心特性

- **统一 LangGraph 1.0+ 智能体运行时**
  - `StateGraph` + `AsyncSqliteSaver` 多轮会话持久化，配合自定义**可重置 reducer**（`new_turn_reset_fields()`），杜绝同一 `thread_id` 下 `sub_results` / `trace_events` / `total_tokens` 跨轮污染。
  - **HITL 人机协同澄清**：遇到极度模糊提问时通过 `interrupt_before=["clarify_node"]` 稳定暂停（兼容 Python 3.10–3.13），点选补充后单次拼接并恢复执行。
  - **并行深度归因 (`Send` API)**：复杂多维问题拆解为 2–4 个正交子问题并发查库，前端 `并行子查询` 标签页逐条展示状态、行数、耗时与高亮 SQL。
  - **真流式 SSE 输出**：`synthesizer_node` 确定性生成图表并透传报告上下文，SSE 层通过 `llm.astream()` 逐 token 推送分析结论（无额外 LLM 调用）。
- **YAML 语义层 + Hybrid RAG + Golden SQL 飞轮**
  - 9 张 Olist 电商表 + `v_products_enriched` 葡→英品类视图 + 15 个认证业务指标版本化管理，基于提问动态 **Schema Linking** 剪枝。
  - **BM25 (`rank_bm25`) + ChromaDB 向量 + RRF 融合 + 可选 Reranker** 与相关性阈值截断；短词查询（如 `GMV`）自适应阈值；鉴权失败自动熔断回退纯 BM25，管理后台更换 Key 后支持热重载。
  - 收藏通过护栏校验的优质 SQL 形成 Golden Few-Shot 记忆。
- **确定性图表绑定 & 结果自检自纠**
  - `ChartBindingSpec` 让 LLM 仅输出图型与列名，真实数值数组由 Python 直接从 DuckDB 返回结果填充，**彻底杜绝图表数值幻觉**。
  - **Result Sanity Verifier**：首次查出 0 行或全 NULL 聚合时自动触发 1 次反思自纠（检查 `'canceled'` 拼写、英文品类、日期范围）。
- **多层安全防线**
  - **SQLGlot AST 护栏**：单语句只读白名单、禁用 DDL/DML/ATTACH/COPY/PRAGMA 及 `read_csv_auto` / `glob` / `getenv` / `sqlite_scan` 等敏感函数、表名白名单校验（自动放行 CTE）、`LIMIT` 自动收紧与跨方言转译。
  - **双层 Python 沙箱**：优先 Docker 只读无网容器；降级 `subprocess_hardened` 模式结合静态 AST 逃逸检查 + 运行时路径围栏（限制 `builtins.open` / `io.open` / `pathlib.Path.open` / `os.listdir` / `os.remove` 等仅访问用户目录，且 `UPLOAD_DIR` 禁写），并如实上报 `sandbox_mode`。
  - **RBAC 与密钥安全**：bcrypt 单向哈希、JWT 鉴权、管理接口 `require_admin`、LLM Key 仅保存在服务端并脱敏回显、支持环境变量 `CORS_ORIGINS` 白名单与元数据地址 SSRF 拦截。
- **零上传浏览器本地预览 + 按需 DuckDB-WASM**
  - 左侧文件区默认 **「零上传」** 模式：纯前端 RFC-4180 CSV/TSV 解析（**UTF-8 → GB18030** 自动解码）、JSON/JSONL、按需懒加载 SheetJS 解析 Excel、Parquet、**浏览器原生 PDF 查看器**（支持缩放/扫描件/新标签打开），全部零网络上传。
  - 左侧栏底部默认折叠 **`高级工具 → 本地 SQL 预览`**，按需从 jsDelivr 懒加载 DuckDB-WASM，直接查询本地 CSV/Excel/Parquet 并自动出图与导出 CSV（零服务端磁盘占用）。
- **管理后台与可观测性**
  - **`/admin`**：用户管理 + **`模型与 API 配置`**（支持 SiliconFlow / DeepSeek / 智谱 / 通义千问 / Moonshot / OpenAI / OpenRouter / 自定义 OpenAI 兼容协议、实时连通性测速、`backend/.env` `0o600` 原子持久化与独立 Embedding 配置）。
  - **`/observability`**：累计请求、成功率、P50/P95 延迟、AST 拦截与 RAG 命中统计、可展开 **Trace Span 水平瀑布图**、语义表与认证指标目录，并支持可选对接 **Langfuse**。
- **FastMCP 标准接入**
  - [backend/mcp_server.py](backend/mcp_server.py) 同时暴露 **4 个 Tools**（含异步 `search_metric_playbook`）、**1 个 Resource**（`autobi://semantic/overview`）与 **1 个 Prompt**（`analyze_olist_metric`），支持 `stdio` / `streamable-http` / `sse`。

---

## 系统架构

```mermaid
flowchart LR
    U["用户 / Next.js 16 工作台"] -->|"零上传本地预览"| L["浏览器解析器 · 原生 PDF · DuckDB-WASM"]
    U -->|"JWT + SSE"| API["FastAPI 后端"]
    API --> R["Router Node (意图路由)"]
    R -->|"极度模糊"| C["HITL interrupt_before clarify_node"]
    C -->|"补充并恢复"| R
    R -->|"sql_query"| RAG["YAML 语义层 + Hybrid RAG"]
    RAG --> SQL["Text2SQL (Structured Output)"]
    SQL --> G["SQLGlot AST 护栏"]
    G --> DB["DuckDB 只读数仓 (155 万行)"]
    DB --> V{"Result Sanity Verifier"}
    V -->|"0 行 / 全 NULL"| SQL
    V -->|"通过"| SYN["确定性图表绑定 + 真流式报告"]
    R -->|"deep_analysis"| FAN["LangGraph Send 并行扇出"]
    FAN --> W["多个 SQL Worker 并发查库"]
    W --> SYN
    R -->|"file_analysis"| FA["Tool Calling Agent (会话 DuckDB + 云端沙箱)"]
    FA --> SYN
    SYN --> TR["SQLite Trace Store / 可选 Langfuse"]
```

---

## 目录结构

```text
Auto-BI/
├── backend/
│   ├── agents/
│   │   ├── runtime.py          # LangGraph 1.0+ 统一运行时（路由/HITL/Send/工具调用/确定性图表）
│   │   ├── state.py            # 可重置 reducer 状态定义（防多轮污染）
│   │   ├── schemas.py          # Pydantic v2 强类型契约（含 ChartBindingSpec）
│   │   ├── llm_setup.py        # LLM 工厂、结构化输出兜底、MockLLM、密钥脱敏
│   │   └── graph.py            # 兼容入口
│   ├── semantic/
│   │   └── olist_semantic.yaml # 9 表 + 视图、15 个认证指标与值域映射
│   ├── services/
│   │   ├── duckdb_engine.py    # 只读 DuckDB 数仓（60s 画像缓存）+ 会话级 GB18030 CSV 注册
│   │   ├── sql_guardrail.py    # SQLGlot AST 安全护栏与方言转译
│   │   ├── rag_service.py      # BM25 + ChromaDB + RRF + Rerank + 热重载 + Golden SQL
│   │   ├── code_sandbox.py     # Docker 优先 / AST + 运行时路径围栏加固沙箱
│   │   ├── file_ingest.py      # 文件上传校验、多编码预览与 PyMuPDF 解析
│   │   ├── semantic_layer.py   # 动态 Schema Linking
│   │   ├── tracing.py          # SQLite TraceStore + 可选 Langfuse
│   │   └── ocr_service.py      # 扫描件 PDF OCR（PaddleOCR-VL-1.5）
│   ├── routers/                # auth / chat_history / omni_data / pet
│   ├── scripts/
│   │   └── load_olist_duckdb.py# Olist 9 张 CSV 幂等导入 DuckDB 脚本
│   ├── evals/                  # 离线/在线评测数据集与脚本
│   ├── tests/test_v3_core.py   # 核心安全、语义层、RAG、DuckDB 与鉴权单测
│   ├── mcp_server.py           # FastMCP Server（Tools + Resource + Prompt）
│   ├── main.py                 # FastAPI 入口与 /api/settings/llm 管理接口
│   ├── requirements.txt
│   └── .env.example
└── frontend/
    └── src/
        ├── app/
        │   ├── page.tsx            # 可交互产品首页（场景切换 + SQL 高亮 + 架构 Bento）
        │   ├── workspace/page.tsx  # 内嵌浮层工作台（零上传预览 + 对话 + 检查器）
        │   ├── observability/page.tsx # Trace Span 瀑布图与语义目录
        │   └── admin/page.tsx      # 用户管理 + LLM API 配置与连通性测试
        ├── components/
        │   ├── admin/LLMSettingsPanel.tsx
        │   ├── omni/               # PipelinePanel / WorkspacePanel / InspectorPanel / LocalSqlPanel 等
        │   ├── ui/SqlHighlight.tsx # 零依赖 SQL 语法高亮
        │   └── EChartsRenderer.tsx # 渐变柱/线/面积/饼/雷达图表渲染
        └── lib/
            ├── local/              # 纯前端文件解析与 DuckDB-WASM 懒加载
            └── api/                # API 客户端与类型定义
```

---

## 快速开始

### 1. 环境准备

- Python **3.10+**（已实测 `3.10.20`）
- Node.js **20+**

### 2. 配置并启动后端

```bash
cd backend
pip install -r requirements.txt
cp .env.example .env
# 在 .env 中至少设置 JWT_SECRET_KEY（LLM_API_KEY 也可启动后在管理后台 /admin 页面填写并测试）
```

> 可选：如果你下载了巴西电商 [Olist 数据集](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce) 的 9 张 CSV，可运行以下命令构建 `backend/data/auto_bi.duckdb`（约 56.8 MB，共 **1,550,922 行** + `v_products_enriched` 视图）：

```bash
python scripts/load_olist_duckdb.py --data-dir /path/to/olist_csvs --out data/auto_bi.duckdb
```

启动 FastAPI：

```bash
uvicorn main:app --host 0.0.0.0 --port 8000
```

后端健康检查：`http://127.0.0.1:8000/health`，接口文档：`http://127.0.0.1:8000/docs`。

### 3. 启动前端

```bash
cd frontend
npm install
npm run build
npx next start -H 0.0.0.0 -p 3000
```

访问：
- 首页：`http://127.0.0.1:3000/`
- 分析工作台：`http://127.0.0.1:3000/workspace`
- 可观测控制台：`http://127.0.0.1:3000/observability`
- 管理后台（含 LLM API 配置）：`http://127.0.0.1:3000/admin`

> `frontend/next.config.ts` 已默认将 `/api/*`、`/health`、`/static/*` 反向代理至 `http://127.0.0.1:8000`。

### 4. 挂载 FastMCP Server（可选）

```bash
# stdio 模式（适配 Cursor / Claude Desktop 等）
python backend/mcp_server.py

# Streamable HTTP 模式
python backend/mcp_server.py --transport streamable-http --port 8088
```

---

## 环境变量说明

完整模板见 [backend/.env.example](backend/.env.example)，核心项如下：

| 变量 | 说明 | 默认值 |
| --- | --- | --- |
| `LLM_API_KEY` | OpenAI 兼容模型密钥（也可在 `/admin` 页面填写并持久化） | 占位符（触发 Mock 模式） |
| `LLM_BASE_URL` | 模型 API 地址 | `https://api.siliconflow.cn/v1` |
| `LLM_MODEL_NAME` | 模型名称 | `Pro/MiniMaxAI/MiniMax-M2.5` |
| `EMBEDDING_*` / `RERANK_*` | 独立向量与重排配置（留空自动回退或走本地 BM25） | 空 |
| `JWT_SECRET_KEY` | JWT 签名密钥（未设置时生成进程内随机密钥） | 空 |
| `CORS_ORIGINS` | 允许的跨域来源（逗号分隔；为 `*` 时自动关闭 credentials） | `*` |
| `SQL_MAX_ROWS` / `SQL_TIMEOUT_SECONDS` | 查询行数与超时上限 | `500` / `15` |
| `SANDBOX_MODE` | 沙箱策略：`auto` / `docker` / `subprocess` | `auto` |
| `LANGFUSE_PUBLIC_KEY` / `SECRET_KEY` | 可选 Langfuse 外部追踪 | 空 |

---

## 测试与实测指标

```bash
cd backend
pytest tests/test_v3_core.py -v
python evals/run_eval.py            # 离线评测
python evals/run_eval.py --live     # 需配置有效 LLM / Embedding Key
```

以下均为本地/测试机实际运行输出（非估算）：

| 测试项 | 结果 |
| --- | --- |
| `pytest tests/test_v3_core.py` | **15 / 15 通过** |
| 离线评测 `evals/run_eval.py` | `rag_recall_at_3`: **8/8** · `rag_false_positive` 拦截: **2/2** · `sql_guardrail_block_rate`: **7/7** · `gold_sql_exec_rate`: **6/6** |
| SQLGlot AST 绕过 Fuzz（注释/`PRAGMA`/`COPY`/`ATTACH`/`read_csv_auto`/`glob`/`getenv`/`sqlite_scan`/CTE `DELETE`/多语句等） | **23 / 23 通过** |
| 在线鲁棒性回归（鉴权/RBAC/路径穿越/GB18030/异常文件/沙箱路径围栏/超限头像/友好 401） | **28 / 28 通过** |
| DuckDB 9 表画像 TTL 缓存（1,550,922 行） | 冷启动 `303.2ms` → 命中缓存 `0.035ms` |
| 多轮 `thread_id` 状态隔离（`deep_analysis` → `sql_query`） | `turn1 subs=3` → `turn2 subs=0, rows=10` |
| 前端 ESLint（重构核心文件）& Next.js 16.2.2 构建 | `0 error / 0 warning` · **8/8 路由通过** |

---

## 安全说明

- 切勿提交 `.env`、`*.db`、`*.duckdb`、`chroma_data/` 与用户上传文件（已在 `.gitignore` 中排除）。
- 无 Docker 权限时，云端 Python 沙箱会诚实上报 `sandbox_mode=subprocess_hardened` 并启用 AST + 运行时路径围栏；**公网多租户生产环境仍强烈建议挂载 Docker 容器隔离**。
- 管理员可在 `/admin` 配置 `LLM_API_KEY`，接口返回均经脱敏处理且要求管理员权限。
- 离线浏览器预览的 Excel 解析器（SheetJS）与可选 DuckDB-WASM 默认从公共 CDN 按需懒加载，以减小首屏与服务端磁盘开销。

## License

MIT License — 详见 [LICENSE](LICENSE)。
