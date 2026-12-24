# Codex knowledge transfer

## Checkout

The designated acceptance clone is `New folder/InsightOs-acceptance`, on `integration/langgraph-acceptance` at `2007af2`. Its history contains root HEAD `3146403` and seven later commits for LangGraph persistence, runtime integration, training and the workspace. The root is on `feature/langgraph-orchestration` with five modified frontend files and untracked archives, checkpoint evidence, the nested clone and training artifacts. Root Git lists a separate prunable worktree at the former sibling path. The nested acceptance clone is independently registered.

Acceptance started with 18 modified tracked paths and one untracked file. Git's normal patch diff showed changes to the Ollama provider, live benchmark and two tests. The remaining 14 paths are training data and manifests with no content patch under the checkout's Git normalization. The untracked `frontend/src/sales-dashboard-data.json` is imported by `SalesDashboard.jsx` and was present for verification. Both working trees and the existing data were preserved.

## Runtime and storage

- `backend/app/main.py` is the FastAPI entry point. Most versioned routes live there. `backend/app/agent/api.py` provides the `/api/v1/chat` router for conversations, execution, workflows, recovery and provider status. Health probes cover the process, PostgreSQL, Redis and MinIO.
- SQLAlchemy models in `backend/app/models` store users, projects, datasets, file metadata, analyses, preprocessing executions, dashboards, conversations, and durable workflow tasks and dependencies. PostgreSQL advisory locks coordinate ingestion and derived operations. Alembic has a single head. LangGraph manages its own checkpoint schema via `app/agent/checkpointer.py`.
- Uploads are checked for supported extension, MIME and content. Parsing and profiling run during upload. Original bytes are stored in MinIO and verified by size and SHA-256 before the database record is marked ready. Idempotent retries reuse verified uploads. The supported formats are CSV, TSV, XLSX, JSON, Parquet and XML. Database connectors were not established as a supported ingestion path.
- Normalization produces Parquet with schema and artifact lineage. Profiling, quality planning, preprocessing, EDA and schema analysis live in their named backend modules. Chart and dashboard definitions can reference verified reports. Multi-dataset analytics, monthly forecasting, supervised evaluation and persisted anomaly EDA exist with input constraints. Schema architecture records recommendations and evidence. Production warehouse provisioning remains separate.
- `docker-compose.yml` defines backend, worker, PostgreSQL, Redis, MinIO and one-shot MinIO initialization. The worker entry point checks Redis and handles process lifecycle. Durable task execution and recovery are explicit application modules. Vite runs the React client separately. Ollama is an external runtime.

## Assistant execution

The chat API scopes work to the workspace owner and selected resources. `runtime.py` and `langgraph_orchestrator.py` coordinate routing, inspection and typed specialist stages. `tools.py` and the application engines supply deterministic evidence. `claim_validation.py` and specialist contracts validate outputs, including numerical assertions, before final presentation. `inspection_handoff.py` builds bounded input from persisted inspection results. PostgreSQL checkpoints and the durable workflow ledger cover distinct parts of recovery.

`model_router.py` resolves explicit override, role environment override, then configured default. Ollama registry eligibility rejects unsupported role assignments and warns on candidates. The router records queue and retry timing and applies deadline and token budgets. `providers.py` sends non-streaming HTTP requests. Its Ollama generation payload uses immediate unload and `model_lifecycle.py` coordinates residency, cleanup and reconciliation. The inference lock is process-local. Deployment-wide exclusivity requires a single serving process or shared admission control.

## Client

`frontend/src/App.jsx` switches workspace views. The implementation is JavaScript and JSX. `ConversationWorkspace.jsx` and `ConversationComposer.jsx` handle the assistant, thread selection and pending or error states. `DataWorkspace.jsx`, `DataExplorer.jsx` and `DataJourney.jsx` support upload, inspection and derived analysis. `SchemaArchitect.jsx`, `Dashboards.jsx`, `DashboardWorkspace.jsx` and `VisualizationCanvas.jsx` cover schema inspection and dashboard authoring and rendering. `WorkspacePages.jsx` contains history and provider views. `api.js` handles API integration and Vite handles local proxy configuration.

## Configuration and operations

Review `.env.example` for names and defaults. Important groups include `DATABASE_URL` and `POSTGRES_*`, `REDIS_URL`, `MINIO_ENDPOINT` and MinIO credentials and bucket names, `INSIGHTOS_LLM_PROVIDER`, `OLLAMA_BASE_URL`, `OLLAMA_MODEL`, `INSIGHTOS_OLLAMA_KEEP_ALIVE`, `INSIGHTOS_LLM_TIMEOUT_SECONDS`, `INSIGHTOS_LLM_RETRY_*`, `INSIGHTOS_LANGGRAPH_CHECKPOINT_REQUIRED` and upload/parser size limits. Provider credentials belong in environment configuration.

Use Python 3.14 and the two backend requirements files. From the root run `python -m pytest backend/tests -q` and `python -m compileall -q backend/app backend/tests`. In `frontend` use `npm ci`, `npm test -- --run`, `npm run lint`, `npm run build` and `npm run dev`. For a disposable local environment, configure the sample environment first, start the Compose services and apply Alembic from the backend directory. Any existing service restart or live migration requires approval.

## Boundaries and debt

Owner checks cover modern workspace, dashboard and chat flows. The identity is a single trusted local profile. Several legacy dataset operations lack the owner guard. See the application readiness report for release gates. Other debt includes live PostgreSQL/MinIO recovery acceptance, live CPU benchmark coverage, a reproducible tracked source for the sales dashboard asset, and genuine streaming integration.
