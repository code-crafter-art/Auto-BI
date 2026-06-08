# Backend Architecture

The backend is a FastAPI application that provides authentication, chat history, classic BI analysis, upload-data analysis, and runtime LLM configuration.

## Core modules

```text
backend/
├── main.py                    # FastAPI application and classic analysis APIs
├── config.py                  # Pydantic settings and database URLs
├── database.py                # Business database engine/session
├── auth_database.py           # Auth database engine/session
├── chat_database.py           # Chat-history database engine/session
├── agents/
│   ├── graph.py               # LangGraph workflow topology
│   ├── nodes.py               # Router, RAG, Text2SQL, validator, executor, analyst
│   ├── state.py               # Agent state definition
│   └── llm_setup.py           # OpenAI-compatible LLM initialization
├── routers/
│   ├── auth.py                # Login/register/profile/admin APIs
│   ├── chat_history.py        # Chat sessions and messages
│   └── omni_data.py           # Upload-data workspace APIs
├── models/
│   ├── user.py                # Auth user model
│   ├── chat.py                # Chat history models
│   └── ecommerce*.py          # Business-analysis example models
└── services/
    ├── code_sandbox.py        # Bounded Python sandbox
    ├── rag_service.py         # ChromaDB + lexical fallback retrieval
    ├── metrics_dict.py        # Business metrics and analysis playbooks
    ├── data_profiler.py       # Schema/profile prompt context
    └── chat_history_service.py
```

## Request flows

### Classic BI

1. `/api/analyze` or `/api/analyze/stream` receives a natural-language query.
2. Chat history is loaded for context.
3. LangGraph routes the request and runs RAG → Text2SQL → validation → execution → chart/insight generation.
4. The result is persisted to chat history and returned to the frontend.

### OmniData Workspace

1. `/api/omni/upload` stores user files in a temporary per-user workspace.
2. `/api/omni/analyze/stream` builds file schema/sample context and retrieves relevant knowledge-base items.
3. The LLM generates Python code, which runs through `services/code_sandbox.py`.
4. Generated CSV/PNG artifacts are listed and downloadable via `/api/omni/generated`.

## Runtime data policy

The backend creates several local runtime artifacts during development:

- SQLite databases (`*.db`)
- ChromaDB vector store (`chroma_data/`)
- logs (`*.log`)
- generated user files

These are intentionally ignored by git.
