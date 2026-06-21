# Auto-BI｜AI 数据分析智能体平台

> 面向业务数据分析场景的 AI Agent 工作台：用自然语言提问，系统自动理解数据、生成 SQL/Python、执行分析，并输出图表、表格与业务洞察。

<p align="center">
  <b>Natural Language → Data Understanding → SQL / Python Generation → Sandboxed Execution → Charts & Insights</b>
</p>

<p align="center">
  <img alt="Next.js" src="https://img.shields.io/badge/Frontend-Next.js%2016-black?logo=nextdotjs" />
  <img alt="React" src="https://img.shields.io/badge/React-19-61DAFB?logo=react&logoColor=black" />
  <img alt="FastAPI" src="https://img.shields.io/badge/Backend-FastAPI-009688?logo=fastapi" />
  <img alt="LangGraph" src="https://img.shields.io/badge/Agent-LangGraph-7c3aed" />
  <img alt="Python" src="https://img.shields.io/badge/Python-3.10+-3776AB?logo=python&logoColor=white" />
  <img alt="License" src="https://img.shields.io/badge/License-MIT-green" />
</p>

**GitHub：** https://github.com/code-crafter-art/Auto-BI

---

## 项目简介

Auto-BI 是一个从 0 到 1 独立开发的 AI 数据分析智能体平台，目标是把传统“取数、写 SQL、写 Python、画图、写结论”的人工分析流程，封装为可交互的对话式分析工作台。

系统提供两类分析模式：

- **Workspace 数据工作区**：上传 CSV / Excel / SQLite / JSON 等结构化数据文件，Agent 自动生成 Python 分析代码，在受限沙箱中执行，并返回图表、表格和分析结论。
- **Classic Text2SQL 分析**：用户用自然语言提问，系统自动生成 SQL，查询业务数据库，并生成 ECharts 可视化图表与业务洞察。

---

## 核心功能

- **自然语言数据分析**：支持数据质量检查、趋势分析、多维拆解、异常识别、指标对比和结构化报告生成。
- **LangGraph Agent 工作流**：编排意图识别、RAG 检索、SQL/Python 生成、语法校验、沙箱执行、结果总结等步骤。
- **RAG 指标口径增强**：基于 ChromaDB 构建指标口径与分析方法知识库，提升业务理解和分析结论的专业性。
- **多数据源接入**：支持 CSV、Excel、SQLite、JSON 文件上传分析，也支持连接 SQLite / MySQL 业务库进行查询。
- **安全代码执行**：AI 生成的 Python 代码在受限子进程中运行，限制内存、CPU 时间、执行超时、输出长度和生成文件大小。
- **完整产品化能力**：内置注册登录、JWT 鉴权、个人资料、会话历史、管理员用户管理和多用户数据隔离。
- **可视化分析工作台**：前端采用三栏式布局，集成数据管理、Agent 对话、代码/图表/结果预览等交互体验。

---

## 技术栈

| 模块 | 技术 |
| --- | --- |
| 前端 | Next.js 16、React 19、TypeScript、Tailwind CSS、ECharts |
| 后端 | FastAPI、Python 3.10+、SQLAlchemy、Pydantic、JWT |
| Agent | LangGraph、LangChain、OpenAI-compatible LLM API |
| RAG / 存储 | ChromaDB、SQLite、MySQL |
| 数据分析 | Pandas、Polars、DuckDB、NumPy、Matplotlib、Seaborn、Plotly |
| 工程部署 | Docker、Docker Compose、Linux Shell |

---

## 系统架构

```text
┌─────────────────────────────────────────┐
│              Next.js Frontend           │
│  Workspace / Classic / Admin / Profile  │
└───────────────────┬─────────────────────┘
                    │ REST / SSE
┌───────────────────▼─────────────────────┐
│               FastAPI Backend           │
│ Auth / Chat History / OmniData / LLM    │
└───────┬───────────────────────┬─────────┘
        │                       │
        │                       ├── LangGraph Agent
        │                       │   Router → RAG → SQL/Python → Validate → Execute → Summarize
        │                       │
        ├── Python Sandbox      │
        │   pandas / duckdb / matplotlib / generated artifacts
        │
        └── SQLite / MySQL / ChromaDB / User Workspace
```

---

## 目录结构

```text
Auto-BI/
├── backend/                  # FastAPI 后端与 Agent 服务
│   ├── agents/               # LangGraph 工作流、节点、LLM 初始化
│   ├── models/               # SQLAlchemy 数据模型
│   ├── routers/              # Auth / Chat / OmniData 等 API 路由
│   ├── services/             # RAG、沙箱、数据画像、指标字典等核心服务
│   ├── main.py               # FastAPI 应用入口
│   ├── config.py             # 环境配置
│   └── requirements.txt      # Python 依赖
├── frontend/                 # Next.js + React 前端
│   ├── src/app/              # 页面路由
│   ├── src/components/       # UI 组件
│   ├── src/lib/              # API 客户端与工具函数
│   └── package.json
├── data/                     # 默认演示数据
│   └── demo_business_orders.csv
├── docs/                     # 架构与产品说明文档
├── docker-compose.yml        # Docker 编排配置
├── start-bi                  # 本地一键启动脚本
└── README.md
```

---

## 快速开始

### 1. 克隆项目

```bash
git clone <your-repo-url>
cd Auto-BI
```

### 2. 配置后端环境变量

```bash
cd backend
cp .env.example .env
```

编辑 `backend/.env`，至少填写：

```env
LLM_API_KEY=your_llm_api_key_here
LLM_BASE_URL=https://your-llm-endpoint/v1
LLM_MODEL_NAME=your_model_name
JWT_SECRET_KEY=your_jwt_secret_key_here
```

### 3. 启动后端

```bash
cd backend
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
pip install -r requirements.txt
uvicorn main:app --host 0.0.0.0 --port 8000 --reload
```

### 4. 启动前端

```bash
cd frontend
npm install
npm run dev
```

访问：

```text
http://localhost:3000
```

API 文档：

```text
http://localhost:8000/docs
```

---

## Docker 启动

```bash
docker compose up --build
```

> Docker 模式会启动后端服务和 MySQL。LLM Key、数据库密码等敏感配置请通过本地环境变量或 `.env` 文件自行配置，不要提交到 Git。

---

## 演示数据

项目内置一份合成电商订单数据：

```text
data/demo_business_orders.csv
```

可用于演示销售趋势、利润分析、渠道分析、地区分析、退货率、配送时效、满意度和营销活动效果等常见 BI 场景。

---

## 使用示例

Workspace 模式可以直接上传数据文件并提问：

```text
检查这个数据集的缺失值、重复行和异常值，并给出数据质量报告。
```

```text
按月份分析销售额和利润趋势，生成可视化图表，并总结关键变化原因。
```

```text
从渠道、地区、品类三个维度拆解销售表现，找出增长最快和表现最差的部分。
```

Classic 模式可以对业务数据库提问：

```text
统计各地区销售额 Top 10，并生成柱状图。
```

```text
分析最近 12 个月的订单量和利润变化趋势。
```

---

## 常用检查命令

### 后端 Python 语法检查

```bash
python - <<'PY'
from pathlib import Path
import py_compile

root = Path('backend')
excluded = {'venv', '.venv', 'chroma_data', '__pycache__'}
files = [p for p in root.rglob('*.py') if not any(part in excluded for part in p.parts)]
for path in files:
    py_compile.compile(str(path), doraise=True)
print(f'compiled {len(files)} backend Python files')
PY
```

### 前端检查

```bash
cd frontend
npm run lint
npm run build
```

### 健康检查

```bash
curl http://127.0.0.1:8000/health
curl http://127.0.0.1:3000/health
```

---

## 环境变量说明

| 变量 | 说明 |
| --- | --- |
| `LLM_API_KEY` | OpenAI-compatible LLM API Key |
| `LLM_BASE_URL` | LLM API Base URL |
| `LLM_MODEL_NAME` | 模型名称 |
| `JWT_SECRET_KEY` | 登录态 JWT 签名密钥 |
| `DB_HOST` | `sqlite` 或 MySQL 地址 |
| `DB_PORT` | MySQL 端口 |
| `DB_USER` | MySQL 用户名 |
| `DB_PASSWORD` | MySQL 密码 |
| `DB_NAME` | MySQL 数据库名 |
| `SQLITE_DB_PATH` | 可选，自定义业务 SQLite 路径 |
| `AUTH_SQLITE_DB_PATH` | 可选，自定义用户认证数据库路径 |
| `CHAT_SQLITE_DB_PATH` | 可选，自定义聊天历史数据库路径 |

---

## 安全说明

- `.env`、数据库、日志、向量库、用户上传文件、生成结果和本地缓存均不应提交到 Git。
- AI 生成代码通过受限沙箱执行，默认限制内存、CPU 时间、执行时长、输出长度、图片数量和文件大小。
- 用户上传文件与生成结果按工作区隔离，避免不同用户数据互相污染。
- 默认演示数据为合成数据，不包含真实用户隐私。

---

## 文档

- [系统架构](docs/architecture.md)
- [OmniData 工作区架构](docs/omnidata-architecture.md)
- [后端架构说明](docs/backend-architecture.md)
- [产品规格草案](docs/product-spec.md)
- 实验功能文档：`docs/experimental/`

---

## License

MIT License. See [LICENSE](LICENSE) for details.
