# Shared deadline live evidence

## Source path

`request_admission.py` creates the deadline from PostgreSQL `clock_timestamp()` and persists it in workflow `source_scope`. `_invoke` reconstructs remaining time from the database clock and installs a monotonic in-process budget. `request_workflow.py` checks the budget before and after graph nodes; `model_router.py` bounds provider calls. `_finish` checks the database clock before final persistence and changes late success to failure. The 600 second workflow-task limit remains an individual task limit. These source observations are separate from the live tests below.

## Actual requests and database evidence

| Workflow | Live operation | Evidence |
|---|---|---|
| `53fdd6eacd699869c9ba1bd3a30294f8` | Authenticated 1.7B Everyday Chat | HTTP 200 in 8.87 s; PostgreSQL `completed`, one assistant; admission `2026-12-18 09:15:47.001646` UTC, deadline `2026-12-18T09:35:47.396427+00:00`, remaining ~1192.1 s at read. |
| `c0e0102c9f12ca942d3d7768cd35f6b1` | Authenticated 1.7B request, restart and replay | HTTP 200; deadline unchanged after backend restart, one assistant and one task. |
| `6274139b8daa325e68866f9cc5df0b2d` | 8B clarification interrupt and continuation | Original deadline unchanged after restart; continuation failed planning validation in 140.79 s. |
| `8af567364d489b2baf18daf217da1aa4` | Controlled expiry of real clarification checkpoint | After restart recovery persisted `workflow_deadline_exceeded`, with no task growth. |
| `238bd92afd4c5201384617614a74d805` | Actual 8B continuation after deadline was reduced in isolated database to six seconds | HTTP 200 returned in 6.39 s; PostgreSQL status `failed`, `workflow_deadline_exceeded`. This is live evidence that the remaining budget bounded this provider path; it is a controlled deadline reduction, not an unmodified 1200 second wait. |

The near-deadline workflow started at `2026-12-18 09:26:07.799247` UTC and completed at `09:26:29.371688` UTC. Its persisted failure task key is `request:response:1:failure`, task ID `cf641324dbb34782a9dc4a2e09ae5f7f`.

Ollama `/api/show` returned 200 for all four installed configured tags. Live provider execution was observed for 1.7B and 8B only. No actual 4B or 0.6B handoff was reached, and no complete P90 engine workflow occurred. The provider's internal HTTP timeout value was not captured from Ollama itself; the six-second observed failure and code path support the bound. Live model streaming in the separate streaming route and cancellation of a running synchronous engine were not established by these workflows.

The prior deterministic focused regression (172 passed, 1 skipped) and default backend suite (1403 passed, 12 skipped) remain the baseline; the seven PostgreSQL integration tests above passed in this phase. These scopes are not interchangeable.
