# Integrated live application acceptance

Date: 2026-12-19

## Environment

- Branch: `insightos-2`
- HEAD: `b63b128c49f38668323c37b3d5ee44f00cae6df9`
- Frontend: `http://127.0.0.1:5173/`
- Backend: `http://127.0.0.1:8000/`
- Original PostgreSQL: loopback `55438`, database `insightos`, Alembic `f44a1b2c3d4e`
- Original Redis: loopback `6379`
- Original MinIO: loopback `9000-9001`
- Ollama: loopback `11434`
- Docker application containers: backend, worker, PostgreSQL, Redis and MinIO all running and healthy

The original stack was not restarted or rewritten. Writable verification used disposable PostgreSQL and did not use the original database.

## Browser

| Test ID | Objective | Result | Limitation |
|---|---|---|---|
| BROWSER-01 | Open the application | PASS | Vite served the page and the proxy remained reachable |
| BROWSER-02 | Establish an authenticated session | BLOCKED | The browser displayed Sign in; no authorized existing account was available for automation |
| BROWSER-03 | Submit Dataset 31 workflow | BLOCKED | Requires an existing authorized account and existing accessible dataset |

The unauthenticated protected conversation request returned HTTP 401 `authentication_required`.

During the final browser check, an existing signed-in session became available. It submitted `What is data, in simple terms?` through the normal chat UI, received a persisted assistant response, survived browser refresh, and was restored from Conversation History. The signed-in dataset library showed only the `Chat uploads` project and `No files to show`; it did not expose a Ready dataset for a Dataset 31 analysis. Therefore, live browser sign-in and ordinary chat persistence are verified, while authenticated analytical dataset workflows and dashboards remain blocked by the absence of an accessible Ready dataset in this session.

## Regression verification

| Test ID | Command | Result |
|---|---|---|
| PG-01 | `python backend/scripts/run_disposable_postgres_tests.py` | 26 passed |
| MODEL-01 | focused pytest model/workflow selection | 185 passed, 1 opt-in skip, 17 subtests passed |
| LIVE-01 | live P90 4B probe | 1 passed in 30.22 seconds |
| UI-01 | `npm test -- --run` | 142 passed across 19 files |
| BUILD-01 | `npm run build` | PASS |

No original database writes, model downloads, Git commits or pushes were performed.

## 2026-12-19 authenticated dataset continuation

The earlier browser section records the preceding pass and is superseded for the current browser session. Dataset 31 was present in the authenticated project listing; its file 31 and normalization endpoints returned HTTP 200 with both statuses `Ready`. No ownership mismatch or listing defect was found. Dataset 31's specialist schema inspection still blocked before EDA.

The existing authorized Dataset 27/file 27 was used for the requested summary. Deterministic analysis result 17 was persisted for the correct source scope. The 8B planner and two 4B specialist tasks completed; post-result review and 0.6B presentation were blocked by the account cooldown, leaving the response partial. The same-conversation “Explain the previous result.” request retrieved result 17 without model calls or engine replay.

See [Dataset access reconciliation](DATASET_ACCESS_RECONCILIATION.md), [Authenticated dataset acceptance](AUTHENTICATED_DATASET_ACCEPTANCE.md), [Four-model workflow evidence](FOUR_MODEL_WORKFLOW_EVIDENCE.md), and the [updated acceptance matrix](FINAL_DRAFT_1_ACCEPTANCE_MATRIX.md). Draft 1 remains incomplete.

## 2026-12-21 cooldown and browser recheck

- Git remained on `insightos-2` at `b63b128c49f38668323c37b3d5ee44f00cae6df9`. The worktree had 34 modified tracked files and 32,937 untracked paths; none were reset, cleaned, staged, committed, or pushed.
- The existing PostgreSQL, Redis, and MinIO containers were running on `insightos-acceptance_postgres_data`, `insightos-acceptance_redis_data`, and `insightos_minio_community_data`. A read-only identity query returned database `insightos` at `172.19.0.4:5432`, Alembic revision `f44a1b2c3d4e`; Redis returned `PONG`, and MinIO liveness returned HTTP 200. No data-service container was restarted by this acceptance.
- A read-only backend database query returned user 2's `model_tokens_used = 24,000`, cooldown deadline `2026-12-19 23:27:31.697739 UTC`, and database time `2026-12-21 15:48:41 UTC`. The deadline had elapsed. The account-budget implementation clears the expired counter during the next admitted generation; this pass did not send a model request. The local Ollama tag listing included `qwen3:1.7b`, `qwen3:8b`, `qwen3:4b-instruct`, and `qwen3:0.6b`. No separate provider remaining-token capacity was exposed by the checked local provider.
- Only the frontend dev server was started, at `http://127.0.0.1:5173/`; the backend and data services were left running. Reloading the pre-existing app page displayed the sign-in form, and `/api/v1/workspace/profile` returned HTTP 401. No authenticated InsightOS page or usable authenticated browser session was available to this workflow.
- No credentials were entered, no model request or dataset/dashboard operation was submitted, and no new workflow, message, engine execution, or EDA artifact was created. The earlier persisted Dataset 27 workflow and result 17 remain historical evidence; they were not advanced or revalidated in this pass.

The expired cooldown is no longer the observed blocker. Authenticated browser access is required before the remaining 4B interpretation, 8B review, 0.6B presentation, final persistence, and requested follow-ups can be resumed. These stages remain untested; Draft 1 remains incomplete.

## 2026-12-21 authenticated continuation attempt

The user authenticated the existing InsightOS browser page. The normal history UI opened project 3, conversation 75, with Dataset 27/file 27 and its partial response. A read-only query confirmed workflow `1c9294276dda3bed95fb0907a1cfe2fe` was `partial`, and EDA analysis 17 was `Completed` for dataset/file 27. The earlier messages 217 and 219 remain the original partial response and successful prior-result retrieval.

The browser submitted one continuation request: “Continue the partially completed Dataset 27 analysis in this conversation from persisted EDA result 17. Finish the remaining evidence-grounded interpretation, evidence review, and presentation validation, then persist one concise final response for this continuation. Keep the source scope to dataset 27/file 27. Use only verified backend evidence and reject unsupported claims. Do not rerun the previous EDA just to restate its result; let the evidence review determine whether a distinct deterministic analysis is actually needed.”

| Evidence | Observed value |
|---|---|
| Conversation / project | 75 / 3 |
| Request ID | `77dd4990-f66e-43f6-8451-c5c03b6b5c9c` |
| Continuation workflow | `6cfc930c5d2c339ccf49581a5f6d6d18` |
| Persisted messages | User 224, assistant 225; one assistant response for this submission |
| Browser POST | `/api/v1/chat/conversations/75/messages`, HTTP 200 |
| First model invocation | Ollama `qwen3:8b`, role `orchestrator`, category `routing`; completed in 92,778 ms, input 1,439 and output 66 tokens |
| Failed model invocation | Ollama `qwen3:8b`, role `orchestrator`, category `routing`; `provider_timeout` after 521,986 ms, no provider response status or measured token counts, zero retries |
| Failed workflow stage | `plan` (522,951 ms); route selected `data_intelligence`; final workflow status `failed`, error `provider_timeout` |
| Deterministic evidence | Existing `get_eda_result` task for analysis 17 completed. No `run_eda_analysis` task was added; the file 27 EDA table still contained only result 17 |
| Final persisted assistant content | “The configured model did not respond before the request timed out.” Message 225 is a failure response, not a completed analytical answer |

The read-only account check before submission showed the cooldown deadline had elapsed; the expired 24,000 counter was cleared on admission. After the successful 8B call, the account showed 1,505 tokens used and no active cooldown. Ollama listed the configured tags, and `qwen3:8b` was resident. The second call had no measured usage and did not complete.

The workflow had an original deadline of `2026-12-21T16:28:51.362729Z`, failed at `2026-12-21T16:18:55.944519Z`, and persisted no `waiting_for` recovery state. Because the failure response was already persisted, no recovery retry was attempted; replaying the same request would return that response, while a new prompt would create a different workflow. To avoid a repeated provider probe and preserve the successful EDA result, no retry was sent.

No 4B interpretation, 8B evidence review, or 0.6B presentation call completed. The regional investigation and changed-objective follow-ups were not run. Earlier-result retrieval was already verified by message 219; analysis 17 was also retrieved during this continuation without re-execution. Dashboard and Dataset 31 work were not attempted. The live four-model acceptance gate remains **FAILED/BLOCKED**, and Draft 1 remains incomplete.

## 2026-12-21 Orchestrator timeout investigation and correction

The historical graph transition was intentional: the first 8B plan selected `get_eda_result`; after that verified retrieval, `validate_evidence` returned the graph to `orchestrator_plan` so the model could decide whether a distinct operation was needed. The objective remained the continuation request from message 224, with verified result 17 newly available. The second call was not a retry or validator repair. The prompt grew from 1,439 input tokens on the completed call to 6,009 on the failed replan. The Ollama log shows prompt processing through 5,120 tokens at 265 seconds and cancellation after 78 generated tokens.

The bounded correction compacts the verified result before the next planning prompt without changing stored EDA evidence, model roles, timeouts, or graph decisions. A read-only projection of the historical tool result reduced its serialized size from 18,077 to 11,108 characters while retaining result ID 17, dataset/file 27/27, the 1,000 analyzed rows, provenance verification, and 33 findings. Focused workflow/router tests passed (105 tests, 17 subtests). No live model call, browser replay, EDA rerun, or service restart was performed for this correction.

The planner request is capped at 390 seconds, versus the 660-second Orchestrator profile; the absolute workflow deadline is 1,200 seconds. The failure occurred before the workflow deadline, but telemetry duration was 521,986 ms, 131,986 ms longer than the nominal 390-second cap. Per-phase HTTP timeouts and failure-time lifecycle cleanup explain how total telemetry can exceed that cap; the exact historical phase breakdown and any contribution from memory pressure or unrecorded contention remain unverified. See [Orchestrator reliability evidence](ORCHESTRATOR_RELIABILITY_EVIDENCE.md). The live four-model gate remains failed; no end-to-end performance improvement is claimed.

## 2026-12-21 Post-compaction reliability verification

The existing result-17 planner prompt was reconstructed read-only. Compaction reduced serialized evidence from 18,077 to 11,108 characters, but the assembled prompt decreased only from 19,738 to 18,848 characters (~4.5%) because evidence was already clipped to 12,000 characters. The historical 6,009 input-token count is pre-compaction; no post-change token count or live inference is available.

The 390-second value bounds the provider attempt, not the entire failure lifecycle. HTTPX 0.29.0 applies a scalar timeout to connect/read/write/pool phases. After provider failure, model lifecycle cleanup performs residency and unload requests before the router returns; router failure telemetry includes that cleanup. A controlled local timeout-semantics probe and regression test confirmed this mechanism, but historical phase-level timing is unavailable, so the exact extra 131,986 ms cannot be allocated.

Controlled graph and disposable-PostgreSQL regressions verified that a timeout after EDA execution yields a partial response with verified results and an explicit unresolved notice, records `provider_timeout` at review, replays without another model/engine call, and permits a separate Everyday Chat fixture request. That next response used the fixture stub, not live inference. These are **controlled tests, not live browser or live Ollama evidence**. No live model inference, browser workflow, original database write, or data-service restart was performed for this verification.

Phase 1 therefore passes controlled compaction-path, failure-preservation, replay, and independent-admission checks. Live post-compaction performance, the full four-model continuation, regional/changed-objective follow-ups, and the exact historic timeout phase split remain **UNVERIFIED/NOT TESTED**. The acceptance decision remains **INCOMPLETE**.
