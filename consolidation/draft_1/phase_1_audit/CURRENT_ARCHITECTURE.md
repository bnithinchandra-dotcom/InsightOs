# Current architecture

Audit date: 2026-12-16. Current checkout; audit only.


```mermaid
flowchart TD
 UI[React/Vite browser] -->|cookie and mutation header| API[FastAPI]
 API --> Auth[Persisted sessions and ownership]
 API --> DB[(PostgreSQL / desktop SQLite)]
 API --> Obj[MinIO / desktop filesystem]
 API --> Eng[Deterministic parsing ETL quality EDA analytics]
 API --> Outer[Python outer turn loop / Qwen3 8B]
 Outer --> Graph[LangGraph specialist graph]
 Graph --> Four[Qwen3 4B evidence interpretation]
 Graph --> Eng
 Graph --> Small[Qwen3 0.6B presentation]
 Graph --> Saver[(PostgresSaver)]
 Outer --> Ollama[Role router / Ollama provider]
 Four --> Ollama
 Small --> Ollama
 API --> Tasks[Persisted workflow/tasks]
 Worker[Worker connectivity loop] --> Redis[Redis]
```

`backend/app/main.py` owns most REST and deterministic execution. `auth.py`, `authorization.py`, `models.py`, `database.py` provide sessions, ownership, relational persistence and runtime DB selection. `storage.py` selects MinIO/filesystem; `local_runner.py` attempts Alembic bootstrap and Uvicorn loopback serving. Docker Compose defines PostgreSQL/Redis/MinIO/backend/frontend/worker. Desktop SQLite/filesystem is not equivalent: migrations, upload locks and graph checkpointing depend on PostgreSQL.

`agent/api.py` owns chat under `/api/v1/chat`; `runtime.py` owns the outer turn loop, tools and response policy. `langgraph_orchestrator.py` implements the specialist graph; request graph remains scaffold. Specialist order: validate_input → data_intelligence → analytics_decision → execution_gate → deterministic_bi_engine → claim_and_evidence_validation → analytics_interpretation → presentation_specialist, with failure exits. Model roles stay 8B orchestrator, 4B data/evidence analytics, 0.6B presentation. Router/registry/provider/lifecycle handle eligibility, budgets, transport and residency. Evidence/visualization contracts constrain outputs. Persisted workflow rows are separate from PostgresSaver graph state.

`frontend/src/main.jsx` mounts SessionGate/App. Hash routing coordinates datasets, dashboards, assistant, history and advanced tools. `api.js` sends credentialed requests; `assistantStream.js` parses streaming events. DataWorkspace, ConversationWorkspace and dashboard modules consume backend contracts. Worker is a Redis probe, not a job consumer. No installed desktop shell/installer was found.

API_ROUTE_INVENTORY.json records 76 route decorators and source functions/lines; apply router prefixes `/api/v1/auth` and `/api/v1/chat`. SYMBOL_INDEX.json maps active Python symbols. SOURCE_INVENTORY.json lists 70,511 accessible nondependency/noncache files; historical/training files are inventoried, not all content-reviewed. Three inaccessible old temporary directories are recorded. SOURCE_HASHES.json seals 352 application/config/documentation files. Training/Kaggle approvals and model training feasibility remain separate from application runtime evidence.
