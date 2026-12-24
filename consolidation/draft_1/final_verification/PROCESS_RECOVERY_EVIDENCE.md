# Process recovery evidence

## 2026-12-19 recheck

No original process was terminated. The disposable PostgreSQL runner passed 26 tests. The focused model and workflow suite passed 185 tests with one opt-in skip and 17 subtests passed. Live 4B relevance verification passed. The original backend, worker and infrastructure remained running and preserved.

## Frontend restoration regression

The same guarded disposable PostgreSQL runner returned **19 passed, 0 failed, 0 skipped** in 39.09 seconds. The suite repeated final-persistence connection loss and same-request recovery, duplicate replay, dashboard save and stale-revision rejection, plus persisted scheduler process-loss fixtures. Controlled provider and presentation tests are separate. No service or connection on the original stack was terminated.

## Connection-loss and interruption evidence

Run `.venv\Scripts\python.exe backend/scripts/run_disposable_postgres_tests.py` from the workspace root. The runner provisions a temporary PostgreSQL 16 container on a random loopback port, verifies the database nonce and migrates that database to revision `f44a1b2c3d4e`. The baseline returned 18 passed. With the real connection-loss case it returned 19 passed in 59.23 seconds, with no skips.

| Scenario | Status | Injection and assertions |
|---|---|---|
| B, G, H and J | PARTIALLY VERIFIED | `test_worker_process_loss_preserves_execution_identity` terminates a child running the persisted scheduler with a controlled callback. It asserts preserved workflow/task and idempotency identities, one retry for safe work, no retry for unresolved unsafe work and reuse of committed results. The deployed worker and real EDA process remain untested. |
| C and I | PARTIALLY VERIFIED | `test_postgres_lost_response_after_commit_replays_same_message` raises after the controller commits. The retry returns the same workflow and assistant message, preserves two conversation rows and generates once. No backend process restart was involved. |
| D | PARTIALLY VERIFIED | `test_postgres_final_storage_failure_recovers_without_regeneration[connection_loss]` terminated the fixture PostgreSQL session after the assistant flush and before commit. The API returned 503 and preserved the user message. Retrying request `final_storage_failure` recovered the response in the same conversation. Two total messages were persisted, with one generation. The sibling `storage_error` case passed with a raised SQLAlchemy error. Other connection-loss boundaries remain open. |
| A, E and F | NOT VERIFIED | Live backend termination, client disconnect during real execution and application shutdown remain open. |

Fixture identity assertions are in [PostgreSQL request tests](../../../backend/tests/test_request_admission_postgres.py). The fixtures use generated records. The final assistant persistence test uses a controlled Everyday Chat result with no analytical engine or dashboard operation.
