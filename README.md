<div align="center">

# 📊 Auto-BI

### 把「写 SQL → 核口径 → 画图表 → 写报告」，压缩成一句话。

**会自检、敢拒绝、零幻觉画图、还能省服务器资源的 Agentic BI 工作站**

![LangGraph](https://img.shields.io/badge/LangGraph-1.0+-111827?style=flat-square)
![DuckDB](https://img.shields.io/badge/DuckDB-OLAP-F59E0B?style=flat-square)
![SQLGlot](https://img.shields.io/badge/SQLGlot-AST_Guardrail-059669?style=flat-square)
![FastMCP](https://img.shields.io/badge/FastMCP-Tools_%2B_Resource_%2B_Prompt-2563EB?style=flat-square)
![Next.js](https://img.shields.io/badge/Next.js-16-000000?style=flat-square)
![License](https://img.shields.io/badge/License-MIT-64748B?style=flat-square)

</div>

---

## 为什么做这个？

大多数「AI 数据分析」Demo 上线三天就会露馅：

- ❌ **口径乱飞**：问个「准时送达率」，把已取消订单也算进去，或者把 `canceled` 拼成 `cancelled`
- ❌ **安全裸奔**：大模型一抽风来句 `DROP TABLE`、`read_csv_auto('/etc/passwd')`，或者在沙箱里直接 `open('.env')`
- ❌ **图表造假**：报告数字听起来头头是道，柱子高度却是 LLM 自己编出来的
- ❌ **拖慢体验**：传个 50MB Excel 预览直接吃满小鸡服务器；报告还要等半天「唰」地一次蹦出来

**Auto-BI v3.1** 把这些坑一个个填平了。它不追求堆一堆互相聊天的「伪多智能体」，而是把真正影响可用性的环节做成硬工程：

> **预览在你的浏览器（零上传省服务器），AI 与 Python 沙箱在云端（AST + 运行时路径围栏加固）。**

---

## 它能干什么？

| 场景 | 怎么玩 | 背后发生了什么 |
| --- | --- | --- |
| **一句话查 155 万行数仓** | 「各州订单量 Top 10」 | 动态剪枝 Schema → Hybrid RAG 找口径 → SQLGlot 只读校验 → DuckDB 秒查 → 真流式出报告 |
| **太模糊？先问你再干** | 「帮我看看数据」 | 触发 **HITL 断点暂停**，弹出选项卡片等你点选，确认后继续跑 |
| **复杂问题自动并行拆** | 「全面分析订单增长与差评原因」 | LangGraph `Send` API 并发派出 2–4 个子查询 Worker，前端逐条展示状态与高亮 SQL |
| **图表绝不编数字** | 任意查询出图 | LLM 只选「图型 + 列名」，**真实数组由后端从 DuckDB 结果直接填入** |
| **零行 / 全 NULL 会自己反省** | 条件写歪查空了 | Result Sanity Verifier 拦下来提示自检（拼写、英文品类、日期范围），自动重写 1 次 |
| **本地文件零上传直看** | 拖入 CSV / GBK / Excel / PDF | 默认浏览器本地解析预览（PDF 调原生查看器），折叠的「高级工具 → 本地 SQL 预览」按需懒加载 DuckDB-WASM |
| **挂到 Cursor / Claude 用** | 运行 FastMCP Server | 同时暴露 4 个 Tool（含异步检索）、1 个 Resource、1 个 Prompt |
| **后台直接换模型测速** | 打开 `/admin` | 7 家主流预设 + 自定义 OpenAI 兼容协议，支持一键**测试连接**并写入 `.env`（密钥脱敏回显） |

---

## 一张图看懂它怎么思考

```mermaid
flowchart TD
    User(["用户提问 / 上传文件"])

    subgraph Local ["浏览器本地（零上传）"]
        Preview["CSV · GBK · Excel · 原生 PDF · 可选 DuckDB-WASM"]
    end

    subgraph Runtime ["LangGraph 1.0+ 统一运行时"]
        Router{"意图路由 Router"}
        Clarify["HITL 断点澄清<br/>等待用户点选"]
        RAG["YAML 语义层<br/>Hybrid RAG + Schema 剪枝"]
        Text2SQL["Text2SQL<br/>Pydantic 结构化输出"]
        Guard["SQLGlot AST 护栏<br/>只读校验 + LIMIT 收紧"]
        DuckDB[("DuckDB 数仓<br/>155 万行 OLAP")]
        Verifier{"结果自检<br/>0 行 / 全 NULL?"}
        FanOut["Send 并行扇出<br/>2-4 路 SQL Worker"]
        FileAgent["Tool Calling Agent<br/>会话 DuckDB + 云端加固沙箱"]
    end

    subgraph Output ["交付与可观测"]
        Synth["确定性图表绑定<br/>+ 真流式 Markdown 报告"]
        Trace["SQLite Trace 瀑布图<br/>可选对接 Langfuse"]
    end

    User -. "本地直读" .-> Preview
    User -->|"JWT + SSE"| Router

    Router -->|"极度模糊"| Clarify
    Clarify -->|"补充后恢复"| Router
    Router -->|"查数仓"| RAG
    RAG --> Text2SQL --> Guard --> DuckDB --> Verifier
    Verifier -. "重写 1 次" .-> Text2SQL
    Verifier -->|"通过"| Synth

    Router -->|"深度归因"| FanOut --> Synth
    Router -->|"析文件"| FileAgent --> Synth
    Synth --> Trace

    classDef entry fill:#0f172a,stroke:#0f172a,color:#ffffff,font-weight:bold;
    classDef router fill:#eff6ff,stroke:#2563eb,color:#1e3a8a,font-weight:bold;
    classDef safe fill:#ecfdf5,stroke:#059669,color:#065f46;
    classDef warn fill:#fffbeb,stroke:#d97706,color:#92400e;
    classDef parallel fill:#eef2ff,stroke:#4f46e5,color:#312e81;
    classDef local fill:#f8fafc,stroke:#94a3b8,color:#334155;
    classDef out fill:#f0f9ff,stroke:#0284c7,color:#0c4a6e,font-weight:bold;

    class User entry;
    class Router router;
    class Guard,DuckDB,RAG safe;
    class Clarify,Verifier warn;
    class FanOut,FileAgent parallel;
    class Preview,Trace local;
    class Synth out;

    style Local fill:#f8fafc,stroke:#e2e8f0,stroke-dasharray:4 4,color:#475569;
    style Runtime fill:#ffffff,stroke:#cbd5e1,color:#0f172a;
    style Output fill:#f0f9ff,stroke:#bae6fd,color:#0369a1;
```

---

## 实测战绩（真跑出来的，不画饼）

| 检查项 | 实测结果 |
| --- | --- |
| 核心单元测试 `pytest tests/test_v3_core.py` | **15 / 15 通过** |
| 离线评测 `evals/run_eval.py` | RAG Recall@3 **8/8** · 误注入拦截 **2/2** · SQL 拦截 **7/7** · Gold SQL 执行 **6/6** |
| SQLGlot AST 绕过 Fuzz（注释/`PRAGMA`/`COPY`/`ATTACH`/`glob`/`getenv`/`sqlite_scan`/CTE `DELETE` 等） | **23 / 23 拦截通过** |
| 线上鲁棒性回归（鉴权/RBAC/路径穿越/GB18030 中文 CSV/坏文件/沙箱路径围栏/超限头像） | **28 / 28 通过** |
| 155 万行 DuckDB 画像缓存 | 冷查 `303.2ms` → 命中缓存 **`0.035ms`** |
| 多轮 `thread_id` 状态隔离 | `deep_analysis (3 子查询)` → 下一轮 `sql_query (0 残留)` |
| Next.js 16.2.2 构建 & 定向 ESLint | `0 error / 0 warning` · **8 / 8 路由通过** |

---

## 3 分钟跑起来

需要 **Python 3.10+** 和 **Node.js 20+**。

### 1. 启动后端

```bash
cd backend
pip install -r requirements.txt
cp .env.example .env
# 在 .env 里改一下 JWT_SECRET_KEY（LLM Key 启动后去 /admin 页面填也行！）
uvicorn main:app --host 0.0.0.0 --port 8000
```

想体验内置的 **155 万行巴西电商 Olist 数仓**？下好 [Kaggle Olist 9 张 CSV](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce) 后跑一句：

```bash
python scripts/load_olist_duckdb.py --data-dir /path/to/olist_csvs --out data/auto_bi.duckdb
```

> 没配 API Key 也能玩：后端自动走 Mock 模式，**本地零上传文件预览、DuckDB-WASM、管理后台与可观测页面全都能直接体验**。

### 2. 启动前端

```bash
cd frontend
npm install
npm run build
npx next start -H 0.0.0.0 -p 3000
```

打开就能逛：

- 🏠 **首页**：`http://127.0.0.1:3000/`（内置可点击切换的 3 套场景演示 + SQL 语法高亮）
- 💬 **工作台**：`http://127.0.0.1:3000/workspace`
- 📈 **可观测控制台**：`http://127.0.0.1:3000/observability`（Trace Span 水平瀑布图）
- ⚙️ **管理后台**：`http://127.0.0.1:3000/admin`（用户管理 + **LLM API 填配与测速**）

### 3. 接进你的 AI 编辑器（FastMCP）

```bash
# stdio（Cursor / Claude Desktop 等）
python backend/mcp_server.py

# Streamable HTTP
python backend/mcp_server.py --transport streamable-http --port 8088
```

### 4. 跑一遍测试与评测

```bash
cd backend
pytest tests/test_v3_core.py -v
python evals/run_eval.py          # 离线评测
python evals/run_eval.py --live   # 在线评测（需有效 Key）
```

---

## 核心配置（完整模板见 `backend/.env.example`）

| 变量 | 用途 | 默认值 |
| --- | --- | --- |
| `LLM_API_KEY` | OpenAI 兼容密钥（推荐直接在 `/admin` 填写并持久化） | 占位符（Mock 模式） |
| `LLM_BASE_URL` / `LLM_MODEL_NAME` | 模型地址与名称 | SiliconFlow / `Pro/MiniMaxAI/MiniMax-M2.5` |
| `EMBEDDING_*` / `RERANK_*` | 独立向量检索与重排（留空自动回退 BM25） | 空 |
| `JWT_SECRET_KEY` | JWT 签名密钥（不填则进程内随机生成） | 空 |
| `CORS_ORIGINS` | 跨域白名单（生产建议配具体域名） | `*` |
| `SANDBOX_MODE` | `auto` / `docker` / `subprocess` | `auto` |
| `LANGFUSE_PUBLIC_KEY` / `SECRET_KEY` | 可选对接 Langfuse 追踪 | 空 |

---

## 说在前面的安全提醒

- 别把 `.env`、`*.db`、`*.duckdb`、`chroma_data/` 和上传文件提交进 Git（`.gitignore` 已帮你拦好了）。
- 云端 Python 沙箱优先使用 **Docker 只读无网容器**；若宿主机没给 Docker 权限，会自动降级到 `subprocess_hardened`（AST + 运行时路径围栏）并如实上报。**公网多租户生产环境请务必开 Docker 隔离。**
- 本地零上传模式解析 Excel（SheetJS）与可选 DuckDB-WASM 默认从公共 CDN 按需懒加载，不占你服务器的磁盘和首屏流量。

## License

[MIT](LICENSE) — 随便 Fork，面试好用记得回来点个 ⭐。
