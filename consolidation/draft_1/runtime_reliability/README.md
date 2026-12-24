# InsightOS 2 Runtime Reliability Milestone

## Final milestone status

This pass implemented code and evidence across all eight workstreams. It does **not**
complete Draft 1 acceptance. A real NSIS installer was generated and the frozen
sidecar passed `/health`; clean Windows VM, signing, upgrade/uninstall and full
browser/dataset acceptance remain unverified.

## A. Project context

InsightOS 2 is a React/Vite and FastAPI analytics application backed by PostgreSQL,
LangGraph orchestration, Ollama local inference and deterministic ETL, normalization,
EDA, analytics, preprocessing and dashboard engines.

The immutable model responsibilities remain:

| Role | Model |
|---|---|
| Everyday Chat | Qwen3 1.7B |
| Orchestrator | Qwen3 8B |
| Analytics specialist | Qwen3 4B Instruct |
| Presentation specialist | Qwen3 0.6B |

LLMs plan, interpret and present. Backend engines execute, calculate, validate and
persist authoritative results. LangGraph coordinates the central request graph.
PostgreSQL and the existing PostgreSQL LangGraph saver are the supported durable
workflow persistence path.

## B. Previous implementation

Before this pass, the repository already contained:

- Central request graph stages for validation, classification, planning, evidence,
  specialist handoff, clarification and approval.
- PostgreSQL submission/admission idempotency and advisory locking.
- Durable checkpoints and same-workflow clarification/approval continuation.
- Completed engine result reuse and assistant response replay.
- Everyday Chat isolation from data-tool execution.
- Existing specialist scheduling, provenance, claim and visualization validation.
- Dashboard reservation, generation, presentation and persistence stages.
- Historical real controlled-boundary recovery evidence.

## C. Five workstreams

### 1. Runtime performance

**Original problem:** Analytics and specialist workflows had slow historical timings,
and stage timing evidence was incomplete.

**Existing implementation:** Request admission and graph recovery existed, but graph
stage timing was not consistently represented in response metadata.

**Changes in this pass:** The durable graph's guarded nodes now record bounded
per-node durations in `runtime_timing_ms`. Invocation duration is recorded in workflow
scope and response orchestration metadata.

**Important files:**

- `backend/app/agent/request_workflow.py`
- `backend/app/agent/request_admission.py`
- `backend/app/agent/langgraph_orchestrator.py`

**Evidence:** Direct live Ollama calls measured 14.179 s for 1.7B cold, 21.915 s for
1.7B warm, 77.155 s for 8B, 12.895 s for 4B and 5.372 s for 0.6B. These are only
direct provider measurements. Native Uvicorn was restored and `/health`,
`/health/database` and `/health/resources` passed. There are too few 1.7B
observations for P50/P95.

**Status:** `IMPLEMENTED — NOT VERIFIED`

**Remaining:** Authenticated HTTP stage timings, adequate repeated samples, cold/warm
analytics, clarification, approval, dashboard and replay P95 measurements.

### 2. Execution reconciliation

**Original problem:** A process can lose certainty after an engine reservation starts;
a missing response must not trigger automatic replay.

**Existing implementation:** Uncertain non-idempotent engine reservations were
identified and replay was blocked.

**Changes in this pass:** The reserved task is audited and moved to existing
`blocked` task status with `error_code=outcome_uncertain`. Reconciliation evidence
can be attached to task result data, but no claim is accepted unless dispatch
validation later proves it. The central controller raises
`execution_reconciliation_required` and never dispatches the uncertain engine again.

**Important files:**

- `backend/app/agent/request_workflow.py`
- `backend/app/agent/request_admission.py`
- `backend/app/workflow_execution.py`

**Evidence:** Disposable PostgreSQL 16 migration reached head. The full request and
LangGraph PostgreSQL slice passed 41 tests. The isolated uncertain-engine reservation
test passed against PostgreSQL and confirmed no replay callback.

**Status:** `IMPLEMENTED — NOT VERIFIED`

**Remaining:** Operation-specific artifact/result evidence, a tested completed
operation recovery, partial side-effect reconciliation and concurrent/admin decisions.

### 3. Concurrency, replay and recovery

**Original problem:** Missing-assistant replay could deadlock and the previous
regression test hung.

**Root cause:** The replay branch kept the conversation row locked in an outer
SQLAlchemy session while `_finish` tried to acquire the same row lock in a nested
session.

**Changes in this pass:** The replay branch explicitly closes the read-only outer
session before `_invoke` resumes the original workflow. It also adds a daemon-thread
regression test with a 30-second join bound.

**Important files:**

- `backend/app/agent/request_admission.py`
- `backend/tests/test_request_admission_postgres.py`
- `backend/app/agent/request_workflow.py`

**Evidence:** The missing-assistant PostgreSQL regression passed in 5.54 s. It
deletes the assistant row, retries the same request ID, resumes the original workflow,
creates one replacement assistant response and verifies a subsequent retry reuses it.
The request/PostgreSQL recovery suite passed 41 tests.

**Status:** `VERIFIED WITH LIMITATIONS`

**Remaining:** Real simultaneous duplicate submissions, multi-worker continuation,
real backend restart, concurrent approval/rejection and dashboard quota concurrency.

### 4. Resource lifecycle

**Existing implementation:** Model lifecycle serialization, active-generation
leases, verified unloads and streaming-owned worker cleanup exist.

**Changes in this pass:** Graph and invocation timing data permit runtime resource
correlation. No aggressive unload policy or model assignment was changed.

**Evidence:** Direct Ollama model inventory and inference succeeded. A process
memory snapshot was recorded, but no PostgreSQL/MinIO backend process or reliable
Ollama resident-model sample was available for a meaningful memory baseline.

**Status:** `IMPLEMENTED — NOT VERIFIED`

**Remaining:** Backend RSS, Ollama resident RSS, connection counts, repeated-request
memory growth, timeout cleanup and application shutdown measurements.

### 5. Dataset and end-to-end validation

**Dataset inventory:** The existing 3-row/2-column runtime fixture remained identified
as a small integration fixture. The available dataset directories primarily contain
training JSONL/manifests, not a controlled medium or large CSV matrix.

**Evidence:** Existing upload, normalization, EDA and workflow fixture suites remain
covered by the backend suite. No broad HTTP upload/normalization E2E was run in this
pass.

**Status:** `NOT VERIFIED`

**Remaining:** Medium/large CSV matrix, live HTTP upload, deterministic result
checks, live 8B/4B/0.6B orchestration evidence and restart/replay in one application
workflow.

## D. Runtime architecture and execution flow

A normal chat request is admitted under owner/conversation checks, assigned a stable
submission identity and written to a workflow ledger. The durable LangGraph validates
and classifies the request. Everyday Chat is isolated to Qwen3 1.7B; analytics enters
the Qwen3 8B planning stage and existing registered specialist stages.

Backend engines, not model responses, create execution records and authoritative
results. Evidence and claims are validated before presentation. Completed assistant
responses are persisted transactionally with submission identity; replay returns the
same message and workflow identity.

## E. Execution reconciliation

Execution task states use existing workflow task conventions. Running non-idempotent
deterministic engine reservations are outcome uncertain until backend evidence
establishes the operation result. The system never retries an uncertain operation
from a missing response. It marks the task `blocked` with
`outcome_uncertain`, raises reconciliation-required status and preserves diagnostics.

## F. Concurrency and recovery

Request replay is keyed by owner, conversation and request ID, with fingerprint
checking and PostgreSQL advisory locking. The replay lock is released before graph
recovery, preventing nested row-lock deadlocks. Clarification and approval use
LangGraph interrupts and original workflow IDs.

Completed request replay and missing-assistant finalization are covered by the new
PostgreSQL regression; real multi-worker and process-restart acceptance remain open.

## G. Resource lifecycle

The provider lifecycle prevents active-generation model switching and unloads only
when no active generation owns the model. The application shutdown closes the
PostgreSQL checkpoint saver. Temporary and session cleanup remain separate areas
and are not measured here as a successful RAM optimization.

## H. Dataset verification

No medium or large dataset is fabricated or claimed. The only live model checks
used direct prompts, not datasets. Existing small runtime fixtures and backend
fixture suites are fixture evidence, not realistic end-to-end data validation.

## I. Test summary

| Evidence category | Result |
|---|---|
| Backend final | 1392 passed, 12 skipped, 764 subtests passed |
| Frontend full, serial | 139 passed |
| Frontend build | Passed |
| Frontend lint | Passed, 4 existing warnings |
| Request/PostgreSQL recovery | 42 passed |
| Missing-assistant PG regression | 1 passed |
| Live Ollama direct API | 4 role checks plus P90 relevance |
| Native HTTP application | `/health`, database and resource endpoints passed |
| Realistic dataset E2E | Small/fixture only; medium/large live not performed |
| Restart/recovery live HTTP | Not performed |
| Performance P95 | Not calculated: insufficient live samples |
| Native HTTP health/database/resource | Passed |
| Dataset engine fixtures | 144 passed, 68 subtests passed |
| PyInstaller sidecar | Passed |
| NSIS clean-machine package | Installer generated; clean VM/upgrade/uninstall blocked |

The backend baseline and final totals are not additive with the focused PG or direct
model runs.

## J. Known issues

1. Native Uvicorn is available; clean browser and realistic dataset acceptance remain limited.
2. Missing-assistant test was hung before the lock fix and is now passing.
3. No known full-suite backend failures remain; one stale stream test was transient and passed in isolation.
4. Real Docker Compose stack is not running.
5. Realistic medium/large dataset validation is absent.
6. Browser, Windows packaging and clean-laptop acceptance remain outside this milestone.
7. Draft 1 remains incomplete.

## K. Commands

Repository root:

```powershell
Set-Location C:\Users\NITHIN\Desktop\InsightOs2
```

Backend suite:

```powershell
& ".\.venv\Scripts\python.exe" -m pytest backend/tests -q --tb=short
```

Frontend:

```powershell
Set-Location frontend
npm test -- --run
npm run build
npm run lint
```

PostgreSQL:

```powershell
docker run --detach --name insightos-runtime-reliability-pg --publish 127.0.0.1:55440:5432 --env POSTGRES_USER=insightos_verify --env POSTGRES_PASSWORD=DisposableVerificationOnly --env POSTGRES_DB=insightos_verify postgres:16
$dsn="postgresql://insightos_verify:DisposableVerificationOnly@127.0.0.1:55440/insightos_verify"
$env:INSIGHTOS_TEST_POSTGRES_DSN=$dsn
$env:DATABASE_URL=$dsn.Replace("postgresql://","postgresql+psycopg://")
Set-Location backend
& ..\.venv\Scripts\python.exe -m alembic -c alembic.ini upgrade head
Set-Location ..
& ".\.venv\Scripts\python.exe" -m pytest backend/tests/test_request_admission_postgres.py backend/tests/test_request_workflow.py backend/tests/test_request_terminal_validation.py backend/tests/test_langgraph_postgres_integration.py -q --tb=short
docker rm -f insightos-runtime-reliability-pg
```

Live Ollama inventory:

```powershell
Invoke-RestMethod -Uri "http://127.0.0.1:11434/api/tags"
```

Live Ollama chat smoke check:

```powershell
$body=@{model="qwen3:1.7b";messages=@(@{role="user";content="Reply with only: OK"});stream=$false}|ConvertTo-Json -Depth 5
Invoke-RestMethod -Uri "http://127.0.0.1:11434/api/chat" -Method Post -Body $body -ContentType "application/json"
```

These commands verify available local infrastructure; they do not bypass authentication
or claim application HTTP acceptance.

## L. Next steps

1. Complete live missing-assistant, clarification and engine-completion restart checks.
2. Add operation-specific reconciliation evidence for EDA, cleaning, preprocessing and dashboards.
3. Run real concurrent duplicate and two-user PostgreSQL tests.
4. Capture backend/Ollama memory and PostgreSQL connection counts over repeated requests.
5. Run controlled realistic CSV profiles and deterministic result comparisons.
6. Browser screenshot, accessibility and critical browser journey verification.
7. Clean Windows VM install, upgrade, rollback and uninstall verification.

## M. Handover instructions

Start from `backend/app/agent/request_admission.py` for HTTP admission and replay,
`backend/app/agent/request_workflow.py` for graph stages and reconciliation,
`backend/app/workflow_execution.py` for task records and recovery,
and `backend/tests/test_request_admission_postgres.py` for the durable PostgreSQL
regression. Preserve the four model assignments and do not add streaming or training.

The exact evidence under `runtime_reliability/receipts/` is immutable and separate
from this README. Draft 1 remains incomplete until live HTTP, realistic dataset,
restart/recovery and remaining concurrency/resource gates have evidence.

## N. Workstream 6: RAM and memory optimization

### Implementation

- Added `backend/app/resource_policy.py`.
- Added `GET /health/resources` with hardware-profile detection.
- Added `psutil` and a Windows capability policy.
- The policy is deterministic: below 8 GB unsupported profile, 8–15 GB constrained,
  16–31 GB primary, 32 GB capacity profile.
- Model residency policy remains one-model-on-demand.
- Backend settings preserve existing 300-second Ollama reuse while test/unspecified
  settings use immediate release.

### Measurements

Live native host measurement:

- Physical RAM: 15 GB.
- Available RAM: 3 GB.
- Selected profile: `8gb_constrained`.
- Maximum concurrent requests: 1.
- Maximum CSV rows: 250,000.
- Maximum CSV size: 75 MB.
- Native backend RSS: 289.8 MB.

These are real controlled measurements on the development machine, not a verified
8 GB, 16 GB or 32 GB clean-machine matrix. Peak workflow RSS, browser memory,
PostgreSQL RSS and repeated-request retained growth were not measured.

**Status:** `IMPLEMENTED — NOT VERIFIED`

## O. Workstream 7: Windows installation and uninstallation

### Architecture choice

The implementation uses a staged per-user NSIS installer with a PyInstaller backend
sidecar and existing Vite frontend assets. PostgreSQL, Ollama and model ownership
remain separate from application files. No Docker Desktop requirement is introduced.

### Implemented artifacts

- `infrastructure/windows/insightos-backend.spec`
- `infrastructure/windows/build.ps1`
- `infrastructure/windows/insightos.nsi`
- `infrastructure/windows/component_manifest.json`
- `infrastructure/windows/uninstall.py`
- `backend/tests/test_windows_packaging.py`

### Verified

- Frontend production build passed.
- PyInstaller sidecar build passed on Windows 11.
- PyInstaller frozen sidecar launched and returned `/health: healthy`.
- A real NSIS 3.11 installer executable was generated.
- Installer size: 299,502,176 bytes.
- Installer SHA-256: `239336F380601B40943BE132B1846E8437FAA2120134FBC996517731D276423B`.
- Packaging and manifest tests passed.
- Standard and complete uninstall scopes are separated in NSIS.

### Explicitly not verified

- No clean Windows VM or second laptop was available.
- PostgreSQL, Ollama and four-model provisioning were not executed on a clean target.
- Upgrade, rollback, standard uninstall and complete uninstall were not executed.
- No signing identity was available.

**Status:** `IMPLEMENTED — NOT VERIFIED`

## P. Workstream 8: UI/UX redesign

The frontend has a shared design-token system, dark/light themes, responsive
navigation, redesigned overview, data workspace, conversation workspace and
dashboard surfaces. Major route inventory and verification limitations are in
`consolidation/draft_1/UI_UX_DESIGN_SYSTEM.md`.

**Verified:** frontend build, lint, 139 serial frontend tests, browser login,
navigation and completed Everyday Chat response.  
**Not verified:** tablet/narrow screenshots, automated accessibility audit,
dataset upload, dashboard and complete analytics browser journeys.

**Status:** `IMPLEMENTED — NOT VERIFIED`
