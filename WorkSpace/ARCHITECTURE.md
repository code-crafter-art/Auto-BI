# Auto-BI 智能业务数据分析工作站 - 系统架构

## 项目核心概念

一个基于大语言模型和多智能体编排的"AI 数据分析师"系统。用户输入自然语言需求，系统自动检索业务指标定义，编写 SQL 在 MySQL 中查询电商数据，最后自动生成 ECharts 图表配置和商业分析洞察。

---

## 技术栈 (严格遵守)

### 1. 前端层

- **框架**: Next.js (React)
- **语言**: TypeScript
- **样式**: Tailwind CSS + shadcn/ui
- **可视化**: Apache ECharts

### 2. 后端层

- **框架**: Python 3.10+ + FastAPI (纯异步架构)
- **ORM**: SQLAlchemy + pymysql
- **Agent 编排**: LangGraph
- **LLM 集成**: 支持多种 LLM API

### 3. 数据层

- **数据集场景**: [Brazilian E-Commerce Public Dataset by Olist] 作为核心业务测试数据，包含巴西最大百货电商从2016-2018年的10万+订单记录。
- **数据库**: MySQL 8.0 (业务与数据分析主库)
- **ORM**: SQLAlchemy

### 4. RAG 知识库

- **向量库**: ChromaDB (本地轻量级，存储公司专属的"业务指标字典")

---

## 核心多智能体工作流 (LangGraph 状态图)

```text
用户输入
    ↓
1. Router Node
   (意图分析 - 用户想要什么类型的分析?)
    ↓
2. RAG Node
   (检索 ChromaDB - 获取相关业务定义，如"高净值用户"的定义)
    ↓
3. Text2SQL Node
   (生成高准确率 SQL - 结合数据库 Schema 和 RAG 结果)
    ↓
4. Reviewer/Executor Node
   (MySQL 执行 SQL → 如遇报错则返回到 Text2SQL 进行自我修正)
    ↓
5. Analyst/Visualization Node
   (生成 ECharts 图表 JSON + 业务洞察文本)
    ↓
返回给前端 (图表 + 分析)
```

### 节点职责详解

| 节点                  | 输入                | 处理逻辑                             | 输出                   |
| --------------------- | ------------------- | ------------------------------------ | ---------------------- |
| Router                | 原始用户提问        | 分析意图（聚合、对比、趋势、排序等） | 意图标签 + 提问上下文  |
| RAG                   | 意图 + 提问         | 向量检索业务指标字典                 | 相关定义 + Schema 映射 |
| Text2SQL              | RAG结果 + DB Schema | 生成 SQL 查询语句                    | SQL 代码               |
| Reviewer/Executor     | SQL 代码            | 执行 SQL，捕获错误                   | 查询结果或错误信息     |
| Analyst/Visualization | 查询结果            | 生成图表配置 + 分析文本              | ECharts JSON + 文本    |

---

## 项目目录结构 (预期)

```text
Auto-BI/
├── frontend/                 # Next.js 前端项目
│   ├── app/
│   ├── components/          # React 组件库
│   └── ...
├── backend/                 # FastAPI 后端项目
│   ├── main.py              # FastAPI 应用入口
│   ├── requirements.txt      # Python 依赖
│   ├── agents/              # LangGraph 智能体定义
│   ├── routers/             # API 路由
│   ├── models/              # SQLAlchemy 数据模型
│   ├── services/            # 业务逻辑服务
│   └── config.py            # 配置文件
└── ARCHITECTURE.md          # 本文档
```

---

## Phase 开发计划

### Phase 1: 基础设施搭建 ✓ (已完成)

- [X] 创建目录结构
- [X] 生成架构文档
- [X] 后端初始化 (FastAPI 骨架)
- [X] 简单 Mock API 测试
- [X] 独立运行环境配置 (Docker / Conda auto-bi)

### Phase 2: 数据层建设 ✓ (已完成)

- [X] MySQL 数据库设计与初始化
- [X] SQLAlchemy 模型定义
- [X] 业务指标字典设计

### Phase 3: RAG 知识库搭建 ✓ (已完成)

- [X] ChromaDB 集成
- [X] 业务指标字典向量化与入库

### Phase 4: LangGraph 多智能体核心 ✓ (已完成)
- [X] StateGraph 数据传递与图架构编排
- [X] Router Node 实现 (判断分析意图 vs 闲聊)
- [X] RAG Node 实现 (结合 ChromaDB 与自然语言说明增强提示词)
- [X] Text2SQL Node 实现 (对接硅基流动 DeepSeek-V3/Qwen 生成高准确率 SQL)
- [X] Executor Node 实现 (支持 MySQL/SQLite 容错，带上限 3 次的 Self-Correction 智能重写机制)
- [X] Analyst Node 实现 (自动转换为 ECharts 配置和业务洞察 JSON)

### Phase 5: 后端接口服务化 (FastAPI) ✓ (已完成)
- [X] 将 LangGraph 工作流封装为纯异步 FastAPI 接口 (`POST /api/analyze`)
- [X] 实现参数和环境变量加载逻辑隔离 (自动回退至 SQLite 引擎保证 `uvicorn` 随时可用)
- [X] 统一 Response 模型格式 (涵盖 `intent`, `charts`, `insights`, `sql_query`)
- [X] 本地开发跨域与异常拦截机制配置

### Phase 6: 前端可视化开发 ✓ (已完成)
- [X] 前端项目初始化 (Next.js / TypeScript)
- [X] 页面布局与对话交互界面 (Chat UI) 搭建
  - ChatShell / MessageList / Composer / HistoryDialog / Sidebar / Header
- [X] ECharts 图表动态渲染组件集成 (支持柱状图/折线图/饼图/面积图/散点图/雷达图/漏斗图/矩形树图/热力图)
- [X] 与后端 FastAPI 接口串联联调 (REST + SSE 流式，通过 Next.js Rewrites 代理)

### Phase 7: 系统集成与工具链 (待进行)
- [ ] 端到端测试 (后端 pytest + 前端集成测试)
- [ ] Docker 生产环境编排优化 (多阶段构建、Nginx 反向代理)
- [ ] 部署文档与运维手册

---

## 核心设计原则

1. **异步优先**: 后端采用 FastAPI 纯异步架构，充分利用 I/O 并发性能
2. **状态驱动**: LangGraph 状态图管理智能体工作流，便于观察和调试
3. **自我修正**: Text2SQL 生成的 SQL 如遇错误，可将报错返回给 Node 自动重试
4. **本地优先**: 优先使用轻量级本地工具（ChromaDB），减少外部依赖
5. **类型安全**: 前后端均使用 TypeScript/Python 类型注解，提升代码质量

---

## 环境配置

- Python 版本: 3.10+
- Node.js 版本: 18+ (for Next.js)
- MySQL 版本: 8.0+
- 其他依赖: 见 `backend/requirements.txt` 和 `frontend/package.json`

---

## 参考资源

- [LangGraph 文档](https://langchain-ai.github.io/langgraph/)
- [FastAPI 文档](https://fastapi.tiangolo.com/)
- [Next.js 文档](https://nextjs.org/docs)
- [ECharts 文档](https://echarts.apache.org/)
- [ChromaDB 文档](https://docs.trychroma.com/)

---

**最后更新**: 2026-05-29
**状态**: Phase 6 (前端可视化开发) 已完成，Phase 7 (系统集成与工具链) 进行中

---

## 常用开发命令

### 重启后端服务 (PowerShell)
在 VS Code 终端中执行以下命令（如果因为报错或修改依赖后需要重启）：
```powershell
cd "d:\Auto-BI (智能业务数据分析工作站)\WorkSpace\backend"
.\venv\Scripts\activate
python main.py
```
*(按 `Ctrl+C` 可停止服务)*
