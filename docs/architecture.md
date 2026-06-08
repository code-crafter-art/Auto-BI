# Auto-BI Architecture

Auto-BI is an AI data analysis workstation with two complementary analysis modes:

- **Workspace Mode**: users upload structured files, and the OmniData agent generates and executes Python analysis code in a bounded sandbox.
- **Classic BI Mode**: users ask natural-language business questions, and a LangGraph workflow generates SQL, validates it, executes it, and returns charts plus insights.

## High-level system

```text
frontend/ Next.js UI
  ├─ Workspace: upload files, select task context, inspect generated artifacts
  ├─ Classic: natural-language BI chat
  └─ Admin/Profile: user management and account settings
        │
        ▼ REST / SSE
backend/ FastAPI
  ├─ routers/auth.py            User auth and profile APIs
  ├─ routers/chat_history.py    Chat history APIs
  ├─ routers/omni_data.py       Upload-data analysis APIs
  ├─ agents/                    LangGraph Classic BI workflow
  └─ services/
       ├─ code_sandbox.py       Bounded Python execution
       ├─ rag_service.py        Metric/playbook retrieval
       ├─ metrics_dict.py       Business metrics and analysis playbooks
       └─ data_profiler.py      Database schema/profile injection
```

## Workspace mode pipeline

```text
Upload files
   ↓
Preview schema/sample rows
   ↓
Retrieve relevant metrics/playbooks from RAG
   ↓
Generate Python code
   ↓
Execute in sandbox
   ↓
Collect stdout/stderr, PNG/CSV artifacts
   ↓
Generate final Markdown report
```

Key implementation files:

- `backend/routers/omni_data.py` — file APIs, SSE analysis pipeline, prompt construction, report generation.
- `backend/services/code_sandbox.py` — subprocess sandbox with memory/time/output/plot limits.
- `frontend/src/app/workspace/page.tsx` — workspace orchestration and SSE handling.
- `frontend/src/components/omni/` — workspace panels, pipeline UI, inspector, generated results panel.

## Classic BI LangGraph workflow

```text
Router
  ↓
RAG retrieval
  ↓
Text2SQL
  ↓
SQL validator
  ↓
SQL executor
  ↓
Analyst / ECharts generation
```

Key implementation files:

- `backend/agents/graph.py` — LangGraph topology.
- `backend/agents/nodes.py` — router, RAG, Text2SQL, validator, executor, analyst nodes.
- `backend/services/rag_service.py` — ChromaDB retrieval with lexical fallback.
- `backend/services/data_profiler.py` — database metadata prompt context.

## Data and storage

- Development uses SQLite by default.
- Production can use MySQL via `backend/.env`.
- Runtime user-uploaded files and generated artifacts are stored in temporary per-user directories and are not committed.
- The committed demo dataset is `data/demo_business_orders.csv`.

## Stability considerations for small servers

The default sandbox configuration is tuned for a 4-core / 4GB machine:

- 75-second execution timeout.
- 1536MB child-process memory cap.
- One thread for common numeric libraries.
- Default max 100000 input rows via `load_data()`.
- Bounded stdout/stderr, generated files, and plot count/size.

These values can be configured with `OMNI_*` environment variables in `backend/.env`.
