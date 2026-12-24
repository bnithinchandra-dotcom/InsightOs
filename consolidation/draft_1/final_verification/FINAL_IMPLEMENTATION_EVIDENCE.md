# Draft 1 final implementation evidence

## Frontend restoration pass

Vite was started on loopback port 5173 using the repository's development command. The unchanged proxy reached the existing backend at `http://localhost:8000`. The app entry point and proxied health routes returned HTTP 200. Protected profile and conversation routes returned the expected HTTP 401 without a session. Browser verification is blocked because no browser surface was available to the session. The original app and infrastructure were left running, and no acceptance records were created. [Environment recheck](CURRENT_ENVIRONMENT_IDENTITY.md), [Integrated workflow evidence](INTEGRATED_WORKFLOW_EVIDENCE.md)

| Verification | Result |
|---|---|
| Full backend suite | 1,472 passed, 0 failed, 18 skipped, 764 subtests passed in 69.30 s. The skipped cases were 16 guarded PostgreSQL tests exercised by the separate runner, one opt-in live Ollama probe and one test requiring dedicated PostgreSQL plus MinIO. |
| Guarded disposable PostgreSQL | 19 passed, 0 failed, 0 skipped. [Process recovery evidence](PROCESS_RECOVERY_EVIDENCE.md) |
| Full frontend suite | 142 passed, 0 failed, 0 skipped across 19 files. |
| Frontend build and lint | Both succeeded. Lint reported eight warnings. |
| Python compilation and Compose validation | Both succeeded. |

The first restricted backend run emitted failures and setup errors. It did not produce a final count and was stopped after the successful rerun. The completed retry used `python -m pytest -q --tb=short -rs -p no:cacheprovider --basetemp <fresh-temporary-directory> backend/tests` with the opt-in Ollama probe disabled and the disposable PostgreSQL DSN unset. This run covered request admission, LangGraph, routing, dashboard APIs and controlled provider and presentation failures. Vite and the application settings required no source changes.

## Previous verification pass

Draft 1 remains incomplete. The original PostgreSQL volume and migration revision match the recorded environment, and Dataset 31's Ready raw object was confirmed in MinIO. Original data was inspected read-only. No application service was restarted by this pass. [Environment recheck](CURRENT_ENVIRONMENT_IDENTITY.md)

The new disposable PostgreSQL case terminates the actual database session before the assistant message commit. The request returned HTTP 503 and recovered with its original request ID. The database contained one user message after rollback and one assistant message after recovery. The generation count remained one. The guarded suite passed 19 tests, including the new case. [Process recovery](PROCESS_RECOVERY_EVIDENCE.md)

Focused backend regressions returned 138 passed, one skipped opt-in live test and 17 passed subtests. Workspace component verification returned 25 passed. The opt-in test was subsequently run separately and passed against Qwen3 4B Instruct in 27.80 seconds. [Workflow evidence](INTEGRATED_WORKFLOW_EVIDENCE.md)

Authenticated browser workflows, production interruption, original-stack restart and application-wide load profiling remain open. [Current acceptance matrix](FINAL_DRAFT_1_ACCEPTANCE_MATRIX.md), [Resource profiling](RESOURCE_PROFILING_EVIDENCE.md)

## Historical implementation evidence

Draft 1 remains incomplete. Writable fixtures ran only in disposable PostgreSQL 16. The installed application database was used for a read-only planning probe.

## Process interruption

| Test | Injection | Result |
|---|---|---|
| ENGINE-PROCESS-01 | Killed a child process with a committed non-idempotent running reservation | Task blocked, stable workflow and task identities, zero replays |
| ENGINE-PROCESS-02 | Killed a child process during an explicitly idempotent task | Replacement runner retried once, under the original task ID and idempotency key |
| ENGINE-PROCESS-03 | Killed a child process after result commit | Recovery reused the stored result, zero replays |

The tests run the production persisted task runner against a controlled engine callback. The durable controller also recognizes the scheduler's interrupted-reconciliation marker. Real client disconnect, database connection loss, shutdown of the installed service and an interrupted real EDA remain unverified.

## Summary routing and local probes

The planner requests file metadata for attached data summaries. A successful stored file-list result must identify the admitted Ready file and supply table metadata before it can authorize EDA for that intent. The compact EDA request includes that context. Scope checks, tool contracts and execution validation still apply. Retrieving metadata alone cannot complete an analysis summary. Focused tests cover summary paraphrases, clarification, metadata inspection, Ready state and the transition to a validated EDA plan.

| Model | Production path | Result |
|---|---|---|
| qwen3:1.7b | Everyday Chat prompt and validation with a follow-up. Account bookkeeping bypassed for the probe | Returned `[3, 7]` in 8.64 s |
| qwen3:8b | Production compact EDA planning prompt with original Dataset 31/file 31 metadata from PostgreSQL | Valid univariate EDA proposal for table 0 and 12 columns, no questions, 67.48 s |
| qwen3:4b-instruct | Production interpretation prompt and validator with deterministic P90 fixture | Selected verified P90 4.6, 103.07 s, one model call |
| qwen3:0.6b | Production univariate presentation prompt and validator with the same fixture | Completed in 22.18 s, one model call |

The 8B probe stopped before dispatch. Direct model success does not verify authenticated browser execution, live fault recovery or production latency under load.

## Dashboard workflow and workspace

New dashboards carry owner, conversation, source and revision identity. The API checks the binding and expected revision before admission and again under a dashboard row lock before save. The new revision and recoverable response commit together. A stale request receives 409 with the current revision. Unverified revisions leave the saved dashboard intact.

The workspace offers an explicit revision control for the active saved dashboard. It sends the typed reference from the same conversation, polls an owner-scoped request status endpoint and merges artifacts by persisted dashboard ID. An older replay cannot replace a newer revision. Existing dashboards without a conversation binding can still be displayed and do not offer the revision control. The disposable PostgreSQL case covers initial persistence, revision, same-request replay, progress lookup and stale conflicts. The frontend case covers canvas activation and revision submission through controlled HTTP responses.

## Regression and remaining acceptance

The broad backend run returned **1471 passed, 17 skipped, 764 subtests passed**. A subsequent focused LangGraph summary transition case passed. The disposable PostgreSQL run returned **18 passed**. Frontend tests returned **142 passed**. Build, lint, compilation and Compose validation succeeded. Lint reported warnings.

Original-stack restart, authenticated Dataset 31 EDA and follow-ups, real browser dashboard generation and revision, and application workload profiling are **NOT VERIFIED**. Production shutdown and disconnect coverage remains incomplete. For the redesign handoff, retain stable conversation and dashboard IDs, persisted revision numbers, and server-reported request milestones in the existing workspace architecture.
