# Auto-BI 智能业务数据分析工作站

> 一个面向数据分析师场景的 AI Agent 工作台：上传数据，用自然语言提出问题，系统自动理解数据、生成 Python/SQL、执行分析、产出图表、表格与业务洞察报告。

<p align="center">
  <b>Natural Language → Data Understanding → Code/SQL Generation → Sandboxed Execution → Charts & Insights</b>
</p>

<p align="center">
  <img alt="Next.js" src="https://img.shields.io/badge/Frontend-Next.js%2016-black?logo=nextdotjs" />
  <img alt="FastAPI" src="https://img.shields.io/badge/Backend-FastAPI-009688?logo=fastapi" />
  <img alt="LangGraph" src="https://img.shields.io/badge/Agent-LangGraph-7c3aed" />
  <img alt="TypeScript" src="https://img.shields.io/badge/TypeScript-5.x-3178C6?logo=typescript&logoColor=white" />
  <img alt="Python" src="https://img.shields.io/badge/Python-3.10+-3776AB?logo=python&logoColor=white" />
</p>

---

## ✨ 项目亮点

- **双工作台模式**
  - **Workspace 新版**：上传 CSV / Excel / SQLite / JSON，由 Agent 自动写 Python 分析代码并在沙箱中执行。
  - **Classic 经典版**：自然语言转 SQL，自动查询业务数据库并生成 ECharts 图表。
- **数据分析师 Agent**：支持数据质量检查、趋势分析、渠道/地区/品类分析、异常识别、报告生成等典型分析任务。
- **RAG 知识库增强**：内置业务指标口径与数据分析方法知识库，让分析更像真实数据分析师，而不是泛泛聊天。
- **安全可控代码执行**：Python 沙箱限制 CPU、内存、输出长度、图像大小和执行时间，适配 4C/4G 小服务器。
- **用户体系与历史会话**：支持注册登录、个人资料、头像、聊天历史、管理员用户管理。
- **专业三栏 UI**：左侧数据工作区，中间 Agent 对话与流水线，右侧数据预览和生成结果管理。

---

## 🧭 系统架构

```text
┌──────────────────────────────┐
│         Next.js Frontend      │
│  Workspace / Classic / Admin  │
└───────────────┬──────────────┘
                │ REST / SSE
┌───────────────▼──────────────┐
│          FastAPI Backend      │
│ Auth / Chat / OmniData / LLM  │
└───────┬───────────────┬──────┘
        │               │
        │               ├── LangGraph Agent: Router → RAG → Text2SQL → Validator → Executor → Analyst
        │               │
        ├── Python Sandbox: pandas / matplotlib / generated artifacts
        │
        └── SQLite / MySQL / ChromaDB / temporary user workspace
```

---

## 📁 目录结构

```text
Auto-BI/
├── backend/                  # FastAPI 后端与 Agent 服务
│   ├── agents/               # LangGraph 节点、状态图、LLM 初始化
│   ├── models/               # SQLAlchemy 数据模型
│   ├── routers/              # Auth / Chat History / OmniData API
│   ├── services/             # RAG、沙箱、数据画像、业务指标字典
│   ├── main.py               # FastAPI 入口
│   ├── config.py             # 环境配置
│   └── requirements.txt      # Python 依赖
├── frontend/                 # Next.js + React 前端
│   ├── src/app/              # 页面路由
│   ├── src/components/       # UI 组件
│   ├── src/lib/              # API 客户端、上下文、配置
│   └── package.json
├── data/                     # 默认演示数据
│   └── demo_business_orders.csv
├── docs/                     # 架构与产品说明文档
├── docker-compose.yml        # Docker 编排
└── README.md
```

---

## 🚀 快速开始

### 1. 启动后端

```bash
cd backend
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
pip install -r requirements.txt

cp .env.example .env
# 编辑 .env，填入 LLM_API_KEY / LLM_BASE_URL / LLM_MODEL_NAME / JWT_SECRET_KEY

uvicorn main:app --host 0.0.0.0 --port 8000 --reload
```

后端默认使用 SQLite，适合本地开发；生产环境可切换 MySQL。

### 2. 启动前端

```bash
cd frontend
npm install
npm run dev
```

访问：

```text
http://localhost:3000
```

### 3. 默认演示数据

项目内置一个轻量示例：

```text
data/demo_business_orders.csv
```

它包含 900 条合成电商订单数据，可用于演示：销售趋势、利润分析、渠道分析、地区分析、退货率、配送时效、满意度和营销活动效果。

---

## 🧪 常用命令

### 后端检查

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

### Docker 启动

```bash
docker compose up --build
```

---

## ⚙️ 环境变量

复制 `backend/.env.example` 到 `backend/.env` 后配置：

| 变量 | 说明 |
| --- | --- |
| `LLM_API_KEY` | OpenAI-compatible LLM API Key |
| `LLM_BASE_URL` | LLM API Base URL，例如 SiliconFlow / Zhipu / 自定义网关 |
| `LLM_MODEL_NAME` | 模型名称 |
| `JWT_SECRET_KEY` | 登录态 JWT 签名密钥 |
| `DB_HOST` | `sqlite` 或 MySQL 地址 |
| `SQLITE_DB_PATH` | 可选，自定义业务 SQLite 路径 |
| `OMNI_SANDBOX_MEMORY_MB` | 可选，Python 沙箱内存上限，默认 1536 |
| `OMNI_EXECUTION_TIMEOUT` | 可选，代码执行超时，默认 75 秒 |
| `OMNI_MAX_INPUT_ROWS` | 可选，沙箱默认读取最大行数，默认 100000 |

---

## 🧠 Agent 能力

### Workspace：上传数据分析

1. 上传结构化数据文件。
2. 选择本次任务使用的文件。
3. 输入自然语言问题，例如：
   - “分析各渠道销售额和利润率，生成图表”
   - “检查这个数据集的缺失值、异常值和重复行”
   - “按月份分析销售趋势，并输出一份报告”
4. Agent 自动生成 Python、执行、修复错误并返回结果。

### Classic：Text2SQL BI 分析

1. 用户用自然语言提问。
2. LangGraph 路由意图并检索 RAG 指标口径。
3. LLM 生成 SQL。
4. 系统验证 SQL、执行查询、生成图表和洞察。

---

## 📚 文档

- [系统架构](docs/architecture.md)
- [OmniData 工作区架构](docs/omnidata-architecture.md)
- [后端架构说明](docs/backend-architecture.md)
- [产品规格草案](docs/product-spec.md)

---

## 🔒 安全说明

- `.env`、数据库文件、日志、向量库和用户生成文件均已加入 `.gitignore`。
- Python 分析代码在受限子进程中执行，并限制内存、CPU 时间、输出长度、图像数量和文件大小。
- 默认示例数据为合成数据，不包含真实用户隐私。

---

## 🗺️ Roadmap

- [x] 用户认证与个人中心
- [x] Classic Text2SQL BI Agent
- [x] OmniData 上传数据分析工作区
- [x] RAG 指标与分析方法知识库
- [x] Python 沙箱资源限制
- [x] 聊天历史与管理员页面
- [ ] 报告导出为 PDF / HTML
- [ ] 更细粒度的数据血缘与执行日志
- [ ] Playwright 端到端测试
- [ ] 生产部署模板与反向代理配置

---

## License

MIT
