# Draft 1 remaining implementation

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
