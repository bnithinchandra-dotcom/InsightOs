# Exact durable milestone verification commands

PowerShell, repository root `C:\Users\NITHIN\Desktop\InsightOs2` unless stated.
These commands use the dedicated disposable database and cached backend image.
They do not target the configured user database or download/train any model.
Existing names must be inspected before reprovisioning; do not remove other data.

## Retained PostgreSQL prerequisite

The earlier milestone provisioned the following cached-image fixture, retained
for this run. Do not rerun `docker run` if this container already exists.

```powershell
docker ps --format '{{.Names}} {{.Status}}'
docker run --detach --name insightos-draft1-verification-postgres --publish 127.0.0.1:55432:5432 --env POSTGRES_USER=insightos_verify --env POSTGRES_PASSWORD=DisposableVerificationOnly --env POSTGRES_DB=insightos_verify postgres:16
```

Application tables were already freshly migrated in the previous milestone; this
implementation adds no table migration. Request artifacts reuse existing task
records; LangGraph uses its existing saver setup. The native venv still lacks
Uvicorn, so real network API tests used the cached backend image with source mount.

## Disposable recovery backend

This is the actual machine-specific startup command used, not complete Compose
acceptance. The verification-only static pause is rejected outside the explicitly
named verification environment. The HTTP fixture secret/cookie configuration is
only for this loopback-bound disposable test application, never production.

```powershell
docker run --detach --name insightos-durable-recovery-backend --publish 127.0.0.1:8124:8000 --mount 'type=bind,source=C:\Users\NITHIN\Desktop\InsightOs2\backend,target=/app,readonly' --mount 'type=bind,source=C:\Users\NITHIN\Desktop\InsightOs2\consolidation\draft_1\runtime_verification,target=/verification' --env DATABASE_URL=postgresql+psycopg://insightos_verify:DisposableVerificationOnly@host.docker.internal:55432/insightos_verify --env INSIGHTOS_RUNTIME=desktop --env INSIGHTOS_DATA_DIR=/verification/data --env INSIGHTOS_STORAGE_PATH=/verification/objects --env INSIGHTOS_LANGGRAPH_CHECKPOINT_REQUIRED=true --env INSIGHTOS_SESSION_SECRET=DisposableDurableRecoverySecret2026 --env INSIGHTOS_SESSION_COOKIE_SECURE=false --env OLLAMA_BASE_URL=http://host.docker.internal:11434 --env INSIGHTOS_LLM_PROVIDER=ollama --env OLLAMA_MODEL=qwen3:8b --env EVERYDAY_CHAT_ENABLED=true --env EVERYDAY_CHAT_MODEL=qwen3:1.7b --env INSIGHTOS_LLM_MODEL_ORCHESTRATOR=qwen3:8b --env INSIGHTOS_LLM_MODEL_DATA_INTELLIGENCE=qwen3:4b-instruct --env INSIGHTOS_LLM_MODEL_ANALYTICS=qwen3:4b-instruct --env INSIGHTOS_LLM_MODEL_PRESENTATION=qwen3:0.6b --env INSIGHTOS_ENV=verification --env INSIGHTOS_REQUEST_TEST_PAUSE_AFTER_EXECUTION=1 insightos2-backend:latest
docker restart insightos-durable-recovery-backend
docker logs --tail 12 insightos-durable-recovery-backend
```

## Real API scenarios

Run model probes **sequentially**, outside the Windows filesystem sandbox. Each
run uses a new account/source and writes its own timestamped receipt; inspect
per-step PASS/FAIL, not only process exit code. The scripts use real HTTP
registration/session cookies, never authentication overrides. Restarts inside
the script call `docker restart insightos-durable-recovery-backend` and verify
healthy startup. Only fixture PostgreSQL is read for execution evidence.

```powershell
.\.venv\Scripts\python.exe -B consolidation/draft_1/verify_durable_recovery.py --approval-only
.\.venv\Scripts\python.exe -B consolidation/draft_1/verify_durable_recovery.py
.\.venv\Scripts\python.exe -B consolidation/draft_1/verify_durable_recovery.py --clarification-only
.\.venv\Scripts\python.exe -B consolidation/draft_1/verify_durable_recovery.py --analytics-only
.\.venv\Scripts\python.exe -B consolidation/draft_1/verify_durable_recovery.py --dashboard-only
.\.venv\Scripts\python.exe -B consolidation/draft_1/summarize_durable_evidence.py
```

The positive receipts are `20261217T144232Z.json`, `20261217T145012Z.json` and
`20261217T145803Z.json`. Earlier failed attempts remain in that directory.
The read-only summary is `20261217T145903Z_summary.json`.

## Backend suites

Final broader matrix below: **407 passed, 1 skipped, 90 subtests**, 47.88 s.
It ran outside the filesystem sandbox, with real PostgreSQL integration enabled,
and with no inference probe running. One earlier concurrent-inference run had a
diagnostic cancellation race (401 passed/1 failed/1 skipped); its isolated and
full idle reruns passed unchanged assertions.

```powershell
$env:TEMP=(Resolve-Path consolidation/draft_1/runtime_verification/tmp).Path
$env:TMP=$env:TEMP
$env:TMPDIR=$env:TEMP
$env:INSIGHTOS_TEST_POSTGRES_DSN='postgresql://insightos_verify:DisposableVerificationOnly@127.0.0.1:55432/insightos_verify'
.\.venv\Scripts\python.exe -m pytest backend/tests/test_agent_streaming_integration.py backend/tests/test_agent_model_lifecycle.py backend/tests/test_agent_runtime.py backend/tests/test_langgraph_orchestrator.py backend/tests/test_langgraph_milestone1.py backend/tests/test_langgraph_postgres_integration.py backend/tests/test_agent_api.py backend/tests/test_everyday_chat.py backend/tests/test_request_terminal_validation.py backend/tests/test_upload_flow.py backend/tests/test_storage_init.py backend/tests/test_request_workflow.py backend/tests/test_request_admission_postgres.py backend/tests/test_workflow_execution.py backend/tests/test_data_cleaning.py backend/tests/test_preprocessing_api.py backend/tests/test_preprocessing_orchestrator.py backend/tests/test_automatic_dashboard.py -q --tb=short
```

Final changed-controller/legacy-checkpoint refusal checks: **39 passed**, 4.71 s.
This includes the final negative checkpoint-identity/compatibility additions after
the broader run; do not add its count to the broader total.

```powershell
.\.venv\Scripts\python.exe -m pytest backend/tests/test_request_workflow.py backend/tests/test_request_admission_postgres.py backend/tests/test_langgraph_milestone1.py -q --tb=short
```

Other meaningful commands used:

```powershell
.\.venv\Scripts\python.exe -m pytest backend/tests/test_request_workflow.py backend/tests/test_request_admission_postgres.py backend/tests/test_workflow_execution.py -q --tb=short
.\.venv\Scripts\python.exe -m pytest backend/tests/test_request_workflow.py backend/tests/test_data_cleaning.py backend/tests/test_preprocessing_api.py backend/tests/test_preprocessing_orchestrator.py -q --tb=short
.\.venv\Scripts\python.exe -m pytest backend/tests/test_request_admission_postgres.py backend/tests/test_request_workflow.py backend/tests/test_automatic_dashboard.py backend/tests/test_agent_streaming_integration.py::StreamTestRouteTests::test_repeated_direct_cancellation_after_first_chunk_finalizes_durably -q --tb=short
```

Results respectively: **44 passed** (11.01 s), **73 passed / 5 subtests**
(13.80 s), **27 passed** (5.84 s). Later additions are covered by the final
broader/focused commands. The remaining skip is the existing opt-in live Ollama
specialist probe; it is not counted as positive runtime evidence.

## Frontend

From `frontend/`, outside the Vite process sandbox:

```powershell
npm test -- --run src/ConversationWorkspace.test.jsx
npm run build
npm run lint
```

Result: **22 passed**, 15.17 s; build passed (262 modules, 747 ms); lint exit 0
with four warnings. The UI test simulates remount after transport failure; it is
not an actual browser refresh acceptance claim.

## Final static checks

```powershell
.\.venv\Scripts\python.exe -m py_compile backend/app/agent/request_workflow.py backend/app/agent/request_admission.py backend/app/agent/api.py backend/app/agent/langgraph_orchestrator.py backend/app/agent/everyday_chat.py backend/app/agent/automatic_dashboard.py backend/app/workflow_execution.py backend/tests/test_request_workflow.py backend/tests/test_request_admission_postgres.py consolidation/draft_1/verify_durable_recovery.py consolidation/draft_1/summarize_durable_evidence.py
git diff --check -- backend/app/agent/api.py backend/app/agent/langgraph_orchestrator.py backend/app/agent/everyday_chat.py backend/app/agent/automatic_dashboard.py backend/app/workflow_execution.py backend/tests/test_everyday_chat.py backend/tests/test_workflow_execution.py frontend/src/ConversationWorkspace.jsx frontend/src/ConversationWorkspace.test.jsx
```

No repository-wide whitespace repair, training action, model download or model
deletion was performed. Verification containers are retained with their data for
review; the execution-boundary flag must not be enabled in production.
The retained normal verification backend on port 8123 was restarted with the final
source and has no execution-pause flag; the existing Vite fixture points there.
This readiness is not browser or full Compose acceptance.
