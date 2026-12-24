# Master reliability evidence

The [final implementation evidence](FINAL_IMPLEMENTATION_EVIDENCE.md) records PostgreSQL process interruption, Dataset 31 planning, dashboard revision and progress, and the production-path model probes. Draft 1 remains incomplete.

## Remaining implementation

The [implementation report](REMAINING_IMPLEMENTATION_REPORT.md) records disposable PostgreSQL safety and replay tests, four-role provider fault coverage, verified analytics fallback, and dashboard artifact deduplication. Live restart prerequisites and browser acceptance remain open.

## Remaining acceptance pass, 2026-12-19

| ID | Setup and workload | Expected and observed | Status and boundary |
|---|---|---|---|
| ENV-01 | Read-only queries through the running backend and Docker identity inspection | Original database and volume agree with the migration record. Dataset 31 has Ready file 31 | PASS. See [environment identity](ORIGINAL_ENVIRONMENT_IDENTITY.md) |
| ENV-02 | HTTP requests through the existing frontend and service checks | Frontend, database proxy and storage proxy each returned 200 | PASS for connectivity only |
| CHAT-01 | Everyday Chat execution with a provider fixture returning empty output twice | Exactly two calls with original objective and history, classified failure, no tool results | PASS. See `test_everyday_repair_exhaustion_never_reports_completion` |
| CHAT-02 | Same execution with truncation on both calls | Exactly two calls with original context, terminal partial response, no tool results | PASS. The actual application contract retains partial text |
| RES-01 | One host sample with no model listed by `ollama ps` | Host total 16,462,712 KiB, free 3,177,048 KiB. Vite working set 20,889,600 bytes. Ollama server working set 19,922,944 bytes | MEASURED SNAPSHOT. Peaks and cleanup NOT VERIFIED |

The Everyday Chat suite returned **42 passed**. The PostgreSQL admission test fixture writes records and includes a test that deletes an assistant message. It was not pointed at the original database or the protected verification database. The required full fault matrices, process restart, authenticated browser workflows, and workload resource profiles remain NOT VERIFIED.

## Historical reliability pass

Draft 1 remains incomplete. This pass repaired a demonstrated planner recovery gap and exercises the existing backend contracts. Full application acceptance requires a passing fault matrix, a restart of the original stack, and browser evidence.

## Environment

Branch `insightos-2`, HEAD `b63b128`. Existing tracked modifications covered Everyday Chat, the router, orchestrator, admission and workflow controllers, runtime, specialist agents, and their tests. This pass changed `request_workflow.py`, `test_request_workflow.py`, `test_agent_model_router.py`, `test_agent_engine_tools.py`, `test_hardening.py`, and the Draft 1 acceptance matrix.

Docker showed healthy `insightos-backend` on 8000, `insightos-worker`, `insightos-postgres` on 55438, `insightos-redis` on 6379, and `insightos-minio` on 9000–9001. Separate verification containers were present. Database identity, migrations, record counts, and frontend process identity were not verified.

## Fault evidence

| ID | Setup and fault | Expected and actual | Status |
|---|---|---|---|
| PLAN-01 | Durable request graph with an in-memory checkpointer and truncated 8B output before a valid clarification | Repair once with original objective, reach clarification, dispatch no tool | Passed |
| PLAN-02 | Same graph with both 8B outputs truncated | Terminate failed after two calls, preserve zero execution references | Passed |
| ROUTER-01 | Provider raises RuntimeError while holding inference slot | Classify as provider unavailable with telemetry and permit the next request | Original test expected the raw error. Updated the assertion to match the existing router contract |

Evidence lives in `backend/tests/test_request_workflow.py` and `backend/tests/test_agent_model_router.py`. The first focused suite returned 153 passed, 1 failed, 8 skipped, and 17 passed subtests. The failure was ROUTER-01's stale exception assertion.

The focused rerun of request workflow, Everyday Chat, LangGraph orchestrator, model router, shared deadline, and PostgreSQL admission tests returned **154 passed, 8 skipped, 17 subtests passed**. PostgreSQL admission requires `INSIGHTOS_TEST_POSTGRES_DSN`.

PRESENT-01 injected an Agent 3 failure after successful deterministic EDA. The existing engine test now checks that EDA remains in the result and that the workflow and presentation stage report partial completion with a labeled fallback. The targeted rerun returned 1 passed, 15 deselected, and 3 subtests passed. Evidence is in `backend/tests/test_agent_engine_tools.py`.

The restricted broad fail-fast run reached 327 passed before the benchmark fixture encountered a Windows temporary directory permission error. An approved run with temporary directory access was used to distinguish later product failures.

The first approved fail-fast run reached 566 passed, 1 skipped, and 547 passed subtests before a second stale raw-exception assertion in `test_hardening.py`. The targeted rerun passed after checking the classified provider error while retaining the inference-slot release assertion.

The next approved run of `python -m pytest -q -x --tb=short backend/tests` completed with **1436 passed, 12 skipped, 764 subtests passed**. After the durable controller's presentation artifact status correction, the request workflow and LangGraph suites were rerun with **85 passed, 1 skipped**. The broad run began before that final status correction.

The requested restart follows the complete four-model and LangGraph fault-injection gates. Those matrices remain incomplete, so the observed running stack was used for inventory only and supplies no restart acceptance evidence.

Existing production code has bounded Everyday Chat repair, structured specialist repair, deterministic presentation fallback, and shared deadline checks. These mechanisms alone do not prove semantic correctness, cancellation, resource-pressure handling, or shutdown recovery across the four roles. The complete per-role fault matrix remains unverified.

## Local inference probes

Each installed role model received the same direct Ollama prompt, “Reply with exactly READY.” Each completed with finish reason `stop`. This is a basic inference and instruction check with a plain text prompt.

| ID | Model | Seconds | Exact output | Exact match |
|---|---|---:|---|---|
| LIVE-01 | qwen3:1.7b | 6.95 | `READY` | Pass |
| LIVE-02 | qwen3:8b | 31.98 | `READY` | Pass |
| LIVE-03 | qwen3:4b-instruct | 13.15 | `READY` | Pass |
| LIVE-04 | qwen3:0.6b | 5.86 | `Ready.` | Fail |

Production prompt, schema, repair and final workflow outcomes remain unverified by these probes.

## Resource snapshot

One Docker observation recorded backend 267.3 MiB, worker 27.98 MiB, PostgreSQL 42.89 MiB, Redis 9.527 MiB, and MinIO 120.9 MiB. CPU readings were respectively 0.19%, 0.00%, 0.08%, 0.74%, and 0.08%. This snapshot excludes host, browser and Ollama memory and cannot establish peaks, concurrency, cleanup, or capacity on 8/16/32 GB systems.

## Workspace audit and redesign handoff

`frontend/src/ConversationWorkspace.jsx` restores visualization artifacts from persisted messages and switches the existing workspace into visualization mode when a response yields artifacts. An automatic dashboard artifact carries a saved dashboard ID and the UI offers a link to open it. This is code inspection only.

The redesign should keep the conversation ID and source scope as workspace identity. Use the current conversation view for both modes. Render the Data Explorer on the left, the canvas in the center and the same chat thread on the right. Make the Explorer collapsible so the canvas fills the freed space. Keep Datasets and Dashboards as primary destinations.

Use admitted request and workflow IDs for progress, clarification, approval and recovery. Display the running state before a verified artifact exists. Switch modes on an explicit visualization workflow decision and render only verified artifacts. Use a persisted dashboard ID and source scope to reopen a dashboard. Send active visualization and dashboard references with follow-ups. The server must authorize those references and return the persisted revision before the UI replaces its current canvas. Verify reload and replay using the same conversation, with stable artifact IDs and no duplicate revisions. Ordinary conversation should stay in chat mode.

## Acceptance gates

| Gate | Status |
|---|---|
| Four-model reliability and complete fault matrix | NOT VERIFIED |
| Bounded recovery | PARTIAL, planner truncation recovery and exhaustion exercised |
| LangGraph integrity, evidence retention, and idempotency | NOT VERIFIED for the full requested boundaries |
| Original application restart and PostgreSQL continuation | NOT VERIFIED |
| Dataset 31 browser summary and follow-up evidence | NOT VERIFIED |
| Dashboard persistence and same conversation workspace transformation | NOT VERIFIED live |
| Resource stability | NOT VERIFIED, one container snapshot |
| Documentation | PARTIAL, audit and frontend handoff recorded here |
