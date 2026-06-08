# OmniData Workspace Architecture

OmniData is the upload-data analysis workspace in Auto-BI. It lets users upload structured files, ask questions in natural language, and receive executed Python analysis results with charts, tables, downloadable artifacts, and a final report.

## UI layout

```text
┌─────────────────┬────────────────────────────────────┬─────────────────────┐
│ Workspace Panel │ Pipeline / Assistant Panel          │ Inspector Panel     │
├─────────────────┼────────────────────────────────────┼─────────────────────┤
│ Upload files    │ Stage progress                      │ File preview        │
│ Select context  │ Chat response                       │ Search/sort table   │
│ Delete files    │ Collapsible technical details       │ Image preview       │
│ User menu       │ Editable generated code             │ Generated results   │
└─────────────────┴────────────────────────────────────┴─────────────────────┘
```

Main frontend files:

- `frontend/src/app/workspace/page.tsx`
- `frontend/src/components/omni/WorkspacePanel.tsx`
- `frontend/src/components/omni/PipelinePanel.tsx`
- `frontend/src/components/omni/InspectorPanel.tsx`
- `frontend/src/components/omni/GeneratedResultsPanel.tsx`

## Backend endpoints

All endpoints are under `/api/omni` and require authentication.

| Method | Path | Purpose |
| --- | --- | --- |
| `POST` | `/upload` | Upload CSV / Excel / SQLite / JSON files |
| `GET` | `/files` | List user-uploaded files |
| `DELETE` | `/files/{filename}` | Delete a user file |
| `GET` | `/preview/{filename}` | Preview uploaded or generated files |
| `POST` | `/analyze/stream` | End-to-end SSE analysis pipeline |
| `POST` | `/execute` | Execute edited Python code manually |
| `GET` | `/generated` | List generated artifacts |
| `GET` | `/generated/{filename}` | Download generated artifacts |
| `POST` | `/cleanup` | Clean user workspace data |

Main backend files:

- `backend/routers/omni_data.py`
- `backend/services/code_sandbox.py`

## Analysis flow

```text
1. User selects task files and asks a question
2. Backend builds schema/sample context for selected files
3. RAG retrieves relevant metric definitions and analysis playbooks
4. LLM generates analysis text + Python code
5. Python code executes in the sandbox
6. Sandbox collects stdout, stderr, PNG plots, CSV/table artifacts
7. LLM generates one final Markdown report from execution results
8. Frontend displays the final report and generated artifacts
```

## Code sandbox design

The sandbox executes generated Python in a subprocess and injects safe helper variables/functions:

- `UPLOAD_DIR` — current user's uploaded-file directory.
- `GENERATED_DIR` — current user's generated-artifact directory.
- `load_data(filename, table=None, max_rows=100000, **kwargs)` — safe file loader for CSV / Excel / JSON / SQLite.
- `list_sqlite_tables(filename)` — inspect SQLite table names.
- `plt` — Matplotlib configured for non-interactive image generation.

Resource limits protect small servers:

- bounded execution timeout;
- bounded memory;
- single-threaded numeric libraries;
- stdout/stderr truncation;
- limited plot count and image size;
- generated artifacts stored outside git-tracked source files.

## Default demo data

The workspace ships with one lightweight synthetic sample:

```text
data/demo_business_orders.csv
```

It is intentionally small enough for low-resource servers while still supporting realistic analysis demos: revenue trend, profit margin, channel performance, customer segment, region/city distribution, returns, satisfaction, delivery time, and campaign effects.
