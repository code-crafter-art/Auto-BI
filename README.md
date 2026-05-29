# Auto-BI 智能业务数据分析工作站

基于 **LangGraph** 多智能体编排与 **大语言模型** 的 AI 数据分析系统。用户输入自然语言需求，系统自动检索业务指标、编写 SQL 查询数据库，并生成 ECharts 可视化图表与商业洞察。

An AI-powered data analysis workstation using LangGraph multi-agent orchestration. Users ask questions in natural language, and the system automatically retrieves business metrics, writes SQL queries, and generates ECharts visualizations with business insights.

## 系统架构 / Architecture

```text
用户输入 (Natural Language)
    ↓
┌─ 1. Router Node ─────────────────────┐
│  意图分析 (data_analysis / chit_chat) │
└──────────┬───────────────────────────┘
           ↓
┌─ 2. RAG Node ────────────────────────┐
│  检索 ChromaDB 业务指标字典           │
└──────────┬───────────────────────────┘
           ↓
┌─ 3. Text2SQL Node ───────────────────┐
│  LLM 生成 SQL 查询语句               │
└──────────┬───────────────────────────┘
           ↓
┌─ 4. Validator / Executor Node ───────┐
│  SQL 语义校验 + 数据库执行 + 自愈重试  │
└──────────┬───────────────────────────┘
           ↓
┌─ 5. Analyst Node ────────────────────┐
│  ECharts 图表 + 业务洞察文本         │
└──────────┬───────────────────────────┘
           ↓
     前端展示 (Chart + Insights)
```

## 技术栈 / Tech Stack

| 层级 | 技术 |
|------|------|
| **前端** | Next.js 16 + React 19 + TypeScript + Tailwind CSS 4 + ECharts 6 |
| **后端** | Python 3.10+ + FastAPI + SQLAlchemy + LangGraph |
| **数据库** | SQLite (开发) / MySQL 8.0 (生产) |
| **向量库** | ChromaDB (业务指标字典) |
| **LLM** | OpenAI 兼容 API (SiliconFlow / Zhipu AI / 自定义) |

## 快速开始 / Quick Start

### 前置要求 / Prerequisites

- Python 3.10+
- Node.js 18+
- 一个兼容 OpenAI 格式的 LLM API Key

### 1. 后端启动 / Backend

```bash
cd WorkSpace/backend

# 安装依赖
pip install -r requirements.txt

# 配置环境变量 (复制并修改)
cp .env.example .env   # 如果存在示例文件，或直接编辑 .env
# 编辑 .env: 填入 LLM_API_KEY、LLM_BASE_URL、LLM_MODEL_NAME

# 启动服务 (默认使用 SQLite，无需 MySQL)
python main.py
```

后端运行在 `http://localhost:8000`。

### 2. 前端启动 / Frontend

```bash
cd WorkSpace/frontend
npm install
npm run dev
```

前端运行在 `http://localhost:3000`。

### 3. 加载测试数据 (可选)

```bash
cd WorkSpace/backend
python scripts/load_olist_data.py
```

测试数据集：[Brazilian E-Commerce Public Dataset by Olist](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce)（约 10 万订单，2016-2018 年）。

## 项目结构 / Project Structure

```
Auto-BI/
├── WorkSpace/
│   ├── backend/                  # FastAPI 后端
│   │   ├── main.py              # 应用入口 + API 路由
│   │   ├── config.py            # 配置管理
│   │   ├── database.py          # 数据库初始化
│   │   ├── agents/              # LangGraph 智能体
│   │   │   ├── graph.py         # 状态图编排
│   │   │   ├── nodes.py         # 各节点实现
│   │   │   ├── state.py         # 状态定义
│   │   │   └── llm_setup.py     # LLM 初始化与动态切换
│   │   ├── routers/             # API 路由
│   │   ├── services/            # 业务服务
│   │   │   ├── rag_service.py   # ChromaDB RAG 检索
│   │   │   ├── data_profiler.py # 数据画像
│   │   │   └── metrics_dict.py  # 业务指标字典
│   │   └── models/              # SQLAlchemy 数据模型
│   ├── frontend/                # Next.js 前端
│   │   ├── src/
│   │   │   ├── app/            # 页面 & 布局
│   │   │   ├── components/     # React 组件
│   │   │   │   ├── chat/       # 对话界面组件
│   │   │   │   ├── layout/     # 布局组件
│   │   │   │   └── auth/       # 认证组件
│   │   │   └── lib/api/        # API 客户端
│   └── docker-compose.yml      # Docker 编排
├── 架构&技术栈/                 # 架构设计文档
│   ├── ARCHITECTURE.md
│   ├── Auto-BI技术栈.md
│   └── LangGraph知识要点.md
└── .gitignore
```

## API 接口 / API Endpoints

| 方法 | 路径 | 说明 |
|------|------|------|
| `GET` | `/health` | 健康检查 |
| `POST` | `/api/analyze` | 自然语言分析 (同步) |
| `POST` | `/api/analyze/stream` | 自然语言分析 (SSE 流式) |
| `GET` | `/api/settings/llm` | 获取 LLM 配置与可选提供商 |
| `POST` | `/api/settings/llm` | 切换 LLM 提供商 |

## LLM 提供商切换 / Switch LLM Provider

前端界面支持运行时切换 LLM 提供商，无需重启服务：

- **SiliconFlow** — `Qwen/Qwen2.5-72B-Instruct`（高速稳定）
- **Zhipu AI** — `GLM-4.7-Flash`（免费但有频率限制）
- **自定义** — 任意 OpenAI 兼容 API

## 核心特性 / Features

- ✅ 自然语言 → SQL 自动生成
- ✅ 多智能体工作流 (LangGraph StateGraph)
- ✅ SQL 语义校验 + 自愈重试机制
- ✅ RAG 业务指标字典检索 (ChromaDB)
- ✅ ECharts 多图表类型自动适配
- ✅ SSE 流式进度推送
- ✅ 多轮对话上下文
- ✅ 运行时 LLM 提供商切换

## 开发计划 / Roadmap

- [x] Phase 1: 基础设施搭建
- [x] Phase 2: 数据层建设
- [x] Phase 3: RAG 知识库搭建
- [x] Phase 4: LangGraph 多智能体核心
- [x] Phase 5: 后端接口服务化
- [x] Phase 6: 前端可视化开发
- [ ] Phase 7: 系统集成与工具链 (测试、Docker、部署文档)

## 许可证 / License

MIT
