# Product Specification

## Product positioning

Auto-BI is an AI data-analysis workstation for analysts, students, and small teams who want to turn raw structured data into charts, tables, and business insights with natural-language instructions.

It combines two product experiences:

1. **Upload-data analysis workspace** — for ad hoc CSV / Excel / SQLite / JSON data analysis.
2. **Classic BI chat** — for natural-language SQL analysis over a configured business database.

## Target users

- Data analysts who need fast exploratory analysis.
- Business users who can describe questions but do not want to write SQL/Python.
- Students learning data analysis workflows.
- Developers building self-hosted AI analyst demos.

## Core user stories

### Workspace mode

- As a user, I can upload one or more structured files.
- As a user, I can choose which files belong to the current task.
- As a user, I can ask “analyze sales trend by month and channel”.
- As a user, I can inspect generated tables and charts.
- As a user, I can view generated Python code in technical details and run edited code manually.
- As a user, I should receive one clean final report, not duplicated draft text.

### Classic mode

- As a user, I can ask a database question in Chinese or English.
- As a user, I can receive generated SQL, charts, and business insight text.
- As a user, I can continue previous chat sessions.

### Admin/profile

- Users can register, log in, update profiles, change passwords, and upload avatars.
- Admin users can manage user accounts.

## Non-goals

- Auto-BI is not a fully isolated multi-tenant production notebook platform.
- Auto-BI does not commit runtime user uploads or generated outputs into git.
- Auto-BI does not vectorize every row of uploaded files by default; it uses schema/sample context plus a metric/playbook RAG knowledge base.

## Quality constraints

- Must run on a small 4-core / 4GB server for demo-scale data.
- Must avoid unbounded generated-code execution.
- Must keep default demo data lightweight.
- Must keep repository structure clean for open-source presentation.

## Default demo

`data/demo_business_orders.csv` is the official demo dataset. It is synthetic and suitable for:

- revenue trend analysis;
- product-category analysis;
- channel performance analysis;
- regional distribution analysis;
- return and satisfaction analysis;
- campaign performance analysis;
- delivery-time analysis;
- data-quality inspection.
