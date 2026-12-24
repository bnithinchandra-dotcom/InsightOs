# Draft 1 remaining implementation

## Current acceptance matrix

| Gate | Status | Verification and scope |
|---|---|---|
| Original PostgreSQL, Dataset 31 Ready file and storage identity | VERIFIED | Backend SQL connection and MinIO object metadata confirmed. [Environment recheck](CURRENT_ENVIRONMENT_IDENTITY.md) |
| Frontend startup and same-origin proxy | VERIFIED | Vite on loopback port 5173, backend health 200 and protected conversations 401 without a session. [Environment recheck](CURRENT_ENVIRONMENT_IDENTITY.md) |
| Intelligent dataset summarization | PARTIALLY VERIFIED | Regression coverage for the reported clarification and wrong-scope plan, deterministic multi-domain EDA, and disposable persistence and replay. Authenticated browser acceptance remains open. [Workflow evidence](INTEGRATED_WORKFLOW_EVIDENCE.md) |
| Evidence-driven planning and completion | PARTIALLY VERIFIED | Durable analytics review, authorized second actions, duplicate rejection, and prior evidence retrieval. Live model and disposable application evidence are recorded separately. [Agentic reasoning evidence](AGENTIC_REASONING_EVIDENCE.md) |
| Browser sign-in and authenticated workspace | BLOCKED | No browser surface or existing session was available to the browser tool. Vite remains running for sign-in. [Workflow evidence](INTEGRATED_WORKFLOW_EVIDENCE.md) |
| Production process interruption and recovery | PARTIALLY VERIFIED | Controlled scheduler subprocess terminations and real disposable PostgreSQL session loss before assistant commit. Full backend, worker, real EDA, shutdown and disconnect coverage remains open. [Process recovery](PROCESS_RECOVERY_EVIDENCE.md) |
| Authenticated Dataset 31 analysis, follow-ups and negative scenarios | BLOCKED | Frontend connectivity restored. Existing account authentication is required. [Workflow evidence](INTEGRATED_WORKFLOW_EVIDENCE.md) |
| Dashboard revision and progress in fixtures | VERIFIED | Disposable PostgreSQL and workspace component suites. [Workflow evidence](INTEGRATED_WORKFLOW_EVIDENCE.md) |
| Live dashboard creation, revision, replay, reload and stale conflicts | BLOCKED | Requires the authenticated browser workflow. [Workflow evidence](INTEGRATED_WORKFLOW_EVIDENCE.md) |
| Integrated four-role workflow and complete fault matrix | PARTIALLY VERIFIED | Installed tags, historical direct probes and controlled role tests. Integrated success remains open. [Workflow evidence](INTEGRATED_WORKFLOW_EVIDENCE.md) |
| Orchestrator replan reliability | PARTIALLY VERIFIED | Historical timeout was traced to an intentional evidence-driven replan with a substantially larger prompt. Verified EDA evidence is now compacted and focused regressions pass; post-change live inference remains untested. [Reliability evidence](ORCHESTRATOR_RELIABILITY_EVIDENCE.md) |
| Application resource profiling | PARTIALLY VERIFIED | Idle container snapshot and initial model residency only. [Resource profiling](RESOURCE_PROFILING_EVIDENCE.md) |
| Original-stack restart and acceptance | BLOCKED | Full disposable interruption matrix and backup/recovery prerequisites are incomplete. [Process recovery](PROCESS_RECOVERY_EVIDENCE.md) |

## Previous acceptance matrix

| Gate | Status | Evidence |
|---|---|---|
| Engine interruption | PARTIALLY VERIFIED | Controlled subprocess kills against disposable PostgreSQL verified blocked unsafe work, safe retry and committed result reuse |
| Dataset 31 | PARTIALLY VERIFIED | Actual Ready file metadata produced a valid local 8B EDA plan. Browser execution and persistence remain open |
| Dashboard revision and progress | VERIFIED IN ISOLATED TESTS | Authorized revision, atomic persistence, replay, stale conflict and workspace contract |
| Four production model roles | PARTIALLY VERIFIED | Four successful direct production-path probes. Live fault recovery remains open |
| Original-stack restart, browser and resource acceptance | NOT VERIFIED | Required full interruption gates remain open |

See [Final implementation evidence](FINAL_IMPLEMENTATION_EVIDENCE.md) for test details. The sections below retain the preceding implementation record.

The original stack is identified in [Original environment identity](ORIGINAL_ENVIRONMENT_IDENTITY.md). This pass used its existing identity evidence and ran writable tests in disposable PostgreSQL containers. Draft 1 remains incomplete.

## Implemented and verified

| ID | Setup and fault | Expected and observed | Evidence and limit |
|---|---|---|---|
| PG-01 | PostgreSQL 16, dynamically mapped loopback port, temporary data filesystem, fresh database and credentials | Migrations reached `f44a1b2c3d4e`. Both integration suites passed. The runner stopped its own container | 12 passed. `backend/scripts/run_disposable_postgres_tests.py`, `backend/tests/postgres_test_identity.py`, both PostgreSQL suites |
| PG-02 | Foreign database names supplied to the test guard | All three rejected before connecting | Passed in broad suite. `test_disposable_guard_rejects_other_database_before_connecting` |
| MODEL-01 | Four assigned roles with the production Ollama providers and controlled HTTP transport faults | Connection retry bounded to two attempts. Timeout, missing model, failed load, memory error and malformed response classified. Each subsequent request could run | 24 cases passed. `backend/tests/test_agent_model_router.py`. Controlled transport, no actual model shutdown or memory pressure |
| ANALYTICS-01 | Verified EDA fixture with P90 of 4.6 and a scheduled model finding of 999 | Rejected the finding, retained the engine evidence, recovered 4.6 from backend evidence and reported partial completion | Passed. `backend/tests/test_langgraph_orchestrator.py`. No repeated engine execution |
| RECOVERY-01 | Lost response after the real PostgreSQL assistant commit, followed by duplicate request and explicit recovery after deadline | Returned the original message and workflow. Two persisted messages, one generation | Passed. `test_postgres_lost_response_after_commit_replays_same_message`. Delivery failure injected at the controller boundary |
| RECOVERY-02 | SQLAlchemy storage error injected after the assistant row was flushed and before its PostgreSQL transaction committed | Returned 503, rolled back the assistant row, then recovered the checkpoint using the same request ID. Persisted one assistant message without regeneration | Passed. `test_postgres_final_storage_failure_recovers_without_regeneration`. Network transport was not interrupted |
| RECOVERY-03 | Running non-idempotent engine reservation, interrupted clarification, subprocess checkpoint restoration, simulated specialist resume | Blocked uncertain reservation and resumed supported checkpoint paths in disposable PostgreSQL | Passed as part of PG-01. This does not exercise termination of a real running engine |
| WORKSPACE-01 | Component receives a committed dashboard and then receives the same response again | Existing conversation shows the visualization canvas. Assistant message and dashboard artifact are merged under stable IDs | Passed in frontend suite. `frontend/src/ConversationWorkspace.test.jsx`. Mocked HTTP response |

The durable controller now surfaces uncertain engine execution as requiring reconciliation. Disconnect metadata distinguishes a recorded completion, an unresolved reservation, and absence of recorded completion. It does not infer that an engine stopped. A transient final storage error tells the client to recover using its existing request ID. Recovery preserves committed successful or partial assistant results after the deadline.

Fallback analytics are derived only after engine provenance, current source and relevance checks. The checkpoint identifies deterministic interpretation separately. The durable controller and legacy runtime retain partial workflow status and expose a labeled fallback result even when presentation itself succeeds.

## Commands and results

- `python backend/scripts/run_disposable_postgres_tests.py` returned 15 passed on the final run, including 12 real PostgreSQL integration tests and three protected-target checks.
- `python -m pytest -q --tb=short backend/tests` returned 1,466 passed, 14 skipped and 764 passed subtests. The earlier run caught an unnecessary ownership query on expired requests with no committed message. The query now runs only when a saved assistant sequence exists.
- The engine tools, router and deadline regression after the final runtime change returned 69 passed and 22 passed subtests. The focused LangGraph and request workflow run returned 86 passed and one skipped.
- `npm test -- --run` returned 142 passed. `npm run build`, `npm run lint`, Python compilation, and `docker compose config --quiet` succeeded. Lint reported warnings.

## Files changed

- Production recovery: `backend/app/agent/langgraph_orchestrator.py`, `request_workflow.py`, `request_admission.py`, and `runtime.py` in the same directory.
- PostgreSQL isolation and tests: `backend/scripts/run_disposable_postgres_tests.py`, `backend/tests/postgres_test_identity.py`, `test_request_admission_postgres.py`, and `test_langgraph_postgres_integration.py`.
- Fault coverage: `backend/tests/test_agent_model_router.py` and `test_langgraph_orchestrator.py`.
- Workspace: `frontend/src/ConversationWorkspace.jsx` and `ConversationWorkspace.test.jsx`.

## Open acceptance and workspace handoff

The current canvas enters visualization mode on the first persisted dashboard artifact from the existing conversation. Use that dashboard ID for reopening and replay. Dashboard updates still require a typed reference to the active persisted dashboard and a server-owned revision check. Admission must authorize the dashboard owner and bind it to the conversation and source scope. A committed revision response should replace the matching artifact. A stale revision should preserve the currently rendered canvas and return a recoverable conflict. The current chat response is terminal, so showing authoritative progress before a dashboard is saved requires an admission or workflow status event tied to the same conversation and request ID. Keep the existing collapsible Explorer, canvas, and chat layout.

The complete role output fault matrix and real engine interruption, shutdown and persistence boundary matrix remain open. Generic Dataset 31 summary requests can still reach metadata retrieval without an authorized EDA plan. The restart prerequisites are unmet. Original stack restart, authenticated Dataset 31 and previous-result workflows, dashboard revisions in the browser, and application workload profiling remain **NOT VERIFIED**. The earlier environment and resource snapshots provide inventory only.

## 2026-12-19 fresh verification

| Gate | Status | 2026-12-19 evidence |
|---|---|---|
| Environment identity | VERIFIED | Branch `insightos-2`, HEAD `b63b128c49f38668323c37b3d5ee44f00cae6df9`, original application containers healthy |
| Disposable PostgreSQL | VERIFIED | 26 passed |
| Focused model/workflow | VERIFIED | 185 passed, 1 opt-in skip, 17 subtests passed |
| Live 4B P90 interpretation | VERIFIED | 1 passed in 30.22 seconds |
| Frontend tests | VERIFIED | 142 passed across 19 files |
| Frontend build | VERIFIED | Vite production build passed |
| Original stack preservation | VERIFIED | No original database write or application restart occurred |
| Authenticated browser | PARTIALLY VERIFIED | Existing signed-in workspace completed and restored an Everyday Chat conversation; no Ready dataset was accessible |
| Integrated four-role browser workflow | BLOCKED | Existing signed-in workspace had no accessible Ready dataset/file |
| Live dashboard browser workflow | BLOCKED | Requires authorized browser session |
| Complete live fault matrix | BLOCKED | Requires disposable infrastructure and/or authorized browser workflow |

Fresh evidence is recorded in [Integrated live acceptance](INTEGRATED_LIVE_APPLICATION_ACCEPTANCE.md), [Four-model workflow](FOUR_MODEL_WORKFLOW_EVIDENCE.md), [Dataset summary](DATASET_SUMMARY_ACCEPTANCE.md), [Dashboard browser acceptance](DASHBOARD_BROWSER_ACCEPTANCE.md), [Model fault matrix](MODEL_FAULT_MATRIX.md), [Process recovery](PROCESS_RECOVERY_EVIDENCE.md), and [Resource profiling](RESOURCE_PROFILING_EVIDENCE.md).

## 2026-12-19 authenticated dataset reconciliation addendum

This addendum supersedes the earlier "no accessible Ready dataset/session" status for the current browser pass. Historical sections above are retained.

| Gate | Current status | Current evidence and limitation |
|---|---|---|
| Authenticated identity and dataset listing | VERIFIED | Existing session resolved to internal user reference U-2. Project 3 belongs to user 2; its unpaged dataset endpoint returned ten datasets, including Dataset 31. No listing or ownership defect found. |
| Dataset 31/file 31 access and normalization | VERIFIED | Dataset 31 is in project 3; file 31 is associated, `Ready`, and normalized `Ready`. File and normalized-artifact endpoints returned HTTP 200. The schema contains 13 blank headers among 25 columns. |
| Dataset 31 analytical summary | BLOCKED | The 4B Data Intelligence schema inspection blocked before EDA. Blank headers may be relevant but are not a proven cause. No Dataset 31 result is claimed. |
| Authenticated Dataset 27 summary and engine | PARTIALLY VERIFIED | Conversation 75/workflow `1c9294276dda3bed95fb0907a1cfe2fe` persisted EDA result 17 for dataset/file 27 and 1,000 rows. The final workflow response remained partial. |
| 8B review and 0.6B presentation | BLOCKED | Model calls were stopped by the account's 24,000-token cooldown. Review decision is null; presentation task failed. |
| Same-conversation previous-result retrieval | VERIFIED | Message 219 retrieved result 17 with `get_eda_result`; no model call or second EDA row. |
| Other analytical follow-ups, negative cases and replay | NOT VERIFIED | Not run while generation was cooldown-limited; no authorization bypass or synthetic success used. |
| Live dashboard creation/revision/replay/stale conflict | NOT VERIFIED | Not attempted while the analytical workflow remained partial; no dashboard ID claimed. |
| Original source-data preservation | VERIFIED | No source dataset/file, user, project or ownership changes. Only the authorized backend process was restarted; database and data-service volumes were retained. Expected conversation/workflow/EDA records were persisted. |

Detailed evidence: [Dataset access reconciliation](DATASET_ACCESS_RECONCILIATION.md), [Authenticated dataset acceptance](AUTHENTICATED_DATASET_ACCEPTANCE.md), [Four-model workflow](FOUR_MODEL_WORKFLOW_EVIDENCE.md), [Dataset summary](DATASET_SUMMARY_ACCEPTANCE.md), and [Dashboard browser acceptance](DASHBOARD_BROWSER_ACCEPTANCE.md). The persisted browser follow-up capture is [browser_dataset27_previous_result.png](browser_dataset27_previous_result.png).

No production code or tests changed in this pass. The account cooldown is not bypassed; Draft 1 remains **INCOMPLETE**.

## 2026-12-21 pre-authentication recheck (superseded below)

| Gate | Current status | Evidence and limitation |
|---|---|---|
| Git/environment preservation | VERIFIED | Branch `insightos-2`, HEAD `b63b128c49f38668323c37b3d5ee44f00cae6df9`; 34 modified tracked files and 32,937 untracked paths preserved. No cleanup, staging, commit, or push. |
| Original PostgreSQL/Redis/MinIO identity | VERIFIED | Existing containers retained volumes `insightos-acceptance_postgres_data`, `insightos-acceptance_redis_data`, and `insightos_minio_community_data`; Redis `PONG`, MinIO liveness HTTP 200. No data-service restart by this pass. |
| Model tags and account cooldown | PARTIALLY VERIFIED | All four assigned local Ollama tags were listed. The 24,000-token cooldown deadline had elapsed, but user 2's stored counter remained 24,000 pending the next admitted generation. No model probe was sent; no provider-side remaining-capacity endpoint was available. |
| Authenticated browser session | BLOCKED | Existing app page displayed Sign in; `/api/v1/workspace/profile` returned HTTP 401. No credentials were entered and no authenticated page was available. Only the frontend dev server was started. |
| Dataset 27 four-model continuation/final persistence | NOT RUN | No browser-initiated model calls; the prior persisted workflow/result remain partial/historical. No new workflow or message IDs. |
| Dataset 27 agentic follow-ups and replay | NOT RUN | Requires authenticated access to the existing conversation; no tool/model/EDA action was submitted. |
| Dataset 31 investigation | NOT RUN | Kept separate; no schema retry or analysis was attempted. |
| Dashboard create/revise/reload/replay/conflict | NOT RUN | No authenticated browser access; no dashboard was created or changed. |

At this point the immediate blocker was authenticated browser access, not an active cooldown. This status is superseded by the later authenticated continuation outcome below. Draft 1 remains **INCOMPLETE**. Detailed observations are in [Integrated live application acceptance](INTEGRATED_LIVE_APPLICATION_ACCEPTANCE.md), [Authenticated dataset acceptance](AUTHENTICATED_DATASET_ACCEPTANCE.md), and [Four-model workflow evidence](FOUR_MODEL_WORKFLOW_EVIDENCE.md).

## 2026-12-21 authenticated continuation outcome

This later attempt supersedes the earlier same-day sign-in blocker; the model failure remains the acceptance blocker.

| Gate | Latest status | Evidence and limitation |
|---|---|---|
| Authenticated browser / existing scope | VERIFIED | User-authenticated browser opened conversation 75, project 3, Dataset 27/file 27. |
| Cooldown clearance | VERIFIED AT APP GATE | The stored five-hour deadline had expired. Admission succeeded; after one successful 8B call, user usage was 1,505 tokens with no active cooldown. No separate provider quota was exposed. |
| Existing result reuse | VERIFIED | Workflow `6cfc930c5d2c339ccf49581a5f6d6d18` retrieved EDA result 17; no new `run_eda_analysis` task or EDA row. |
| Model stage and persistence | FAILED | The request made two `qwen3:8b` orchestrator/routing calls; the second timed out after 521,986 ms in the plan stage (`provider_timeout`). Browser POST returned 200 and persisted user message 224 plus failure assistant message 225; no final analytical response. |
| 4B interpretation / 8B review / 0.6B presentation | NOT COMPLETED | No 4B or 0.6B invocation; 8B evidence review not reached. The workflow is terminal with `waiting_for` unset; no retry was sent. |
| Agentic follow-ups | PARTIAL | Earlier-result retrieval passed historically (message 219); regional comparison and changed-objective follow-ups were not run. |
| Replay/idempotency, dashboard, Dataset 31 | NOT TESTED | No replay was attempted after the terminal timeout; dashboard and Dataset 31 actions were not run. |

Final decision: the authenticated browser and result-reuse gates passed, but the live four-model workflow failed at provider timeout. The requested end-to-end success criterion is **NOT MET**. Draft 1 remains **INCOMPLETE**. See [Integrated live application acceptance](INTEGRATED_LIVE_APPLICATION_ACCEPTANCE.md) for detailed telemetry and IDs.

## 2026-12-21 Orchestrator timeout investigation

The second Qwen3 8B call was an intentional replan after `get_eda_result` returned verified result 17, not a duplicate retry or validation repair. Ollama recorded a 6,009-token prompt and cancellation after 78 generated tokens; the earlier 1,439-token planning call completed. The failure response and persisted EDA result remain intact.

`request_workflow.py` now compacts only successful, source-matched, provenance-verified EDA evidence before planner prompt assembly. This is a context-size correction, not a fixed sequence or a live inference-performance claim. The actual result-17 tool payload projected from 18,077 to 11,108 characters with its result identity, 27/27 source scope, 1,000-row count, verification status, and 33 findings retained. The focused request-workflow and model-router suites passed (105 tests, 17 subtests); no post-change model request or full browser workflow was run.

**Acceptance remains INCOMPLETE.** The 4B interpretation, 8B evidence review, 0.6B presentation, final analytical response, and agentic follow-ups remain uncompleted in the failed live workflow. The timeout-overrun mechanism is explained; the historic phase split and resource-contention attribution remain unverified. See [Orchestrator reliability evidence](ORCHESTRATOR_RELIABILITY_EVIDENCE.md).

## 2026-12-21 Post-compaction Phase 1 verification

| Gate | Result | Evidence |
|---|---|---|
| Compaction in production planner path | PASS | Only successful, provenance-verified, dataset/file-matched EDA retrievals are compacted; wrong scope is rejected, other evidence is preserved, and the original result is unchanged. |
| Prompt reduction | MEASURED, MODEST | Result-17 planner prompt reconstruction: 19,738 → 18,848 characters (890 / ~4.5%); no post-compaction token count or live performance result. |
| 390-second timeout semantics | EXPLAINED, HISTORIC SPLIT UNVERIFIED | HTTPX scalar timeout is per phase; router failure telemetry includes queue wait and synchronous lifecycle cleanup. The exact historical 131,986-ms overrun allocation is not persisted. |
| Failure preservation and replay | PASS IN CONTROLLED TESTS | Verified EDA evidence survives a controlled review timeout as a truthful partial response; same-request replay adds no model/engine call, and a distinct request is admitted. |
| Live post-compaction inference | NOT RUN | Resource/runtime risk remains unbounded; controlled tests do not establish Ollama performance. |

Phase 1 added regression tests and evidence updates only; no production timeout or model-role change was made. The authenticated four-model workflow and follow-up gates remain **NOT MET**, so Draft 1 remains **INCOMPLETE**. Details and commands are in [Orchestrator reliability evidence](ORCHESTRATOR_RELIABILITY_EVIDENCE.md).
