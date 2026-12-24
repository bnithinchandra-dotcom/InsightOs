# Commands used — PowerShell from repository root

For the subsequent durable orchestration/recovery milestone, use
`DURABLE_RECOVERY_COMMANDS.md`. The commands below are the preserved earlier
dispatcher milestone history.

No model download, training, model-tag deletion or user database mutation is part
of these commands. Docker and Vite commands required sandbox escalation here;
native tests that write temporary normalization files also required it.

## Baseline

```powershell
.\.venv\Scripts\python.exe -m pytest backend/tests/test_langgraph_milestone1.py backend/tests/test_everyday_chat.py backend/tests/test_langgraph_orchestrator.py backend/tests/test_langgraph_postgres_integration.py -q --tb=short
```

## Disposable PostgreSQL and real saver tests

```powershell
docker images --format '{{.Repository}}:{{.Tag}}'
docker run --detach --name insightos-draft1-verification-postgres --publish 127.0.0.1:55432:5432 --env POSTGRES_USER=insightos_verify --env POSTGRES_PASSWORD=DisposableVerificationOnly --env POSTGRES_DB=insightos_verify postgres:16
$env:INSIGHTOS_TEST_POSTGRES_DSN='postgresql://insightos_verify:DisposableVerificationOnly@127.0.0.1:55432/insightos_verify'
.\.venv\Scripts\python.exe -m pytest backend/tests/test_langgraph_postgres_integration.py -q --tb=short
```

These fixture credentials are intentionally disposable. Existing containers with
these names must be inspected before rerunning provisioning; do not delete user
containers or attach this script to a user database.

## Final backend suites

The workspace temp directory was created by `verify_authenticated_runtime.py`.
The final successful command ran outside the filesystem sandbox. Redirecting temp
alone did not fix sandbox ACL failures.

```powershell
$env:TEMP=(Resolve-Path consolidation/draft_1/runtime_verification/tmp).Path
$env:TMP=$env:TEMP
$env:TMPDIR=$env:TEMP
$env:INSIGHTOS_TEST_POSTGRES_DSN='postgresql://insightos_verify:DisposableVerificationOnly@127.0.0.1:55432/insightos_verify'
.\.venv\Scripts\python.exe -m pytest backend/tests/test_agent_streaming_integration.py backend/tests/test_agent_model_lifecycle.py backend/tests/test_agent_runtime.py backend/tests/test_langgraph_orchestrator.py backend/tests/test_langgraph_milestone1.py backend/tests/test_langgraph_postgres_integration.py backend/tests/test_agent_api.py backend/tests/test_everyday_chat.py backend/tests/test_request_terminal_validation.py backend/tests/test_upload_flow.py backend/tests/test_storage_init.py -q --tb=short
```

## Real models/API

Run probes sequentially. The authenticated script uses only the disposable DSN,
generates isolated accounts and ingests an existing integration CSV fixture. It
sets checkpoint-required true; it does not substitute SQLite or mock tools.

```powershell
.\.venv\Scripts\python.exe consolidation/draft_1/probe_runtime.py
.\.venv\Scripts\python.exe -B consolidation/draft_1/verify_authenticated_runtime.py
```

## Disposable HTTP backend and actual approval

The cached image supplies installed Uvicorn/dependencies. Source and state mounts
are explicit; the command below is the exact machine-specific command used.

```powershell
docker run --detach --name insightos-draft1-verification-backend --publish 127.0.0.1:8123:8000 --mount 'type=bind,source=C:\Users\NITHIN\Desktop\InsightOs2\backend,target=/app,readonly' --mount 'type=bind,source=C:\Users\NITHIN\Desktop\InsightOs2\consolidation\draft_1\runtime_verification,target=/verification' --env DATABASE_URL=postgresql+psycopg://insightos_verify:DisposableVerificationOnly@host.docker.internal:55432/insightos_verify --env INSIGHTOS_RUNTIME=desktop --env INSIGHTOS_DATA_DIR=/verification/data --env INSIGHTOS_STORAGE_PATH=/verification/objects --env INSIGHTOS_LANGGRAPH_CHECKPOINT_REQUIRED=true --env INSIGHTOS_SESSION_SECRET=DisposableBrowserVerificationSecret2026 --env INSIGHTOS_SESSION_COOKIE_SECURE=false --env OLLAMA_BASE_URL=http://host.docker.internal:11434 --env INSIGHTOS_LLM_PROVIDER=ollama --env OLLAMA_MODEL=qwen3:8b --env EVERYDAY_CHAT_ENABLED=true --env EVERYDAY_CHAT_MODEL=qwen3:1.7b --env INSIGHTOS_LLM_MODEL_ORCHESTRATOR=qwen3:8b --env INSIGHTOS_LLM_MODEL_DATA_INTELLIGENCE=qwen3:4b-instruct --env INSIGHTOS_LLM_MODEL_ANALYTICS=qwen3:4b-instruct --env INSIGHTOS_LLM_MODEL_PRESENTATION=qwen3:0.6b insightos2-backend:latest
docker logs --tail 15 insightos-draft1-verification-backend
docker restart insightos-draft1-verification-backend
Invoke-RestMethod http://127.0.0.1:8123/health
.\.venv\Scripts\python.exe -B consolidation/draft_1/verify_http_approval.py
docker exec insightos-draft1-verification-backend python -m alembic upgrade head
docker compose config --quiet
docker compose ps --format json
```

The loopback-only HTTP fixture uses insecure cookies solely for local verification;
do not use its static secret or cookie setting for production. Wait for confirmed
healthy startup before HTTP calls. The HTTP script disables environment proxies
for its loopback connection.

## Frontend

Run from `frontend/`:

```powershell
npm test -- --run src/ConversationWorkspace.test.jsx
npm run build
npm run lint
$env:VITE_API_PROXY_TARGET='http://127.0.0.1:8123'
npm run dev -- --host 127.0.0.1 --port 5175
```

From repository root: `Invoke-WebRequest http://127.0.0.1:5175/ -UseBasicParsing`.
Computer-use calls were `cua.getBrowser({url:'http://127.0.0.1:5175'})` then
`cua.getState()`: no browser/app surfaces available. No browser success claimed.

## Compilation and scoped whitespace

```powershell
.\.venv\Scripts\python.exe -m py_compile backend/app/agent/api.py backend/app/agent/langgraph_orchestrator.py backend/app/agent/everyday_chat.py backend/app/main.py backend/tests/test_request_terminal_validation.py consolidation/draft_1/verify_authenticated_runtime.py consolidation/draft_1/probe_runtime.py consolidation/draft_1/verify_http_approval.py
git diff --check -- backend/app/agent/api.py backend/app/agent/langgraph_orchestrator.py backend/app/agent/everyday_chat.py backend/app/main.py backend/tests/test_agent_api.py backend/tests/test_everyday_chat.py frontend/src/api.js frontend/src/ConversationWorkspace.jsx frontend/src/ConversationWorkspace.test.jsx docker-compose.yml
```

The disposable PostgreSQL/backend containers and Vite server were retained for
inspection at report creation. Stop these named verification services after
review; do not delete their evidence or any pre-existing application data.
