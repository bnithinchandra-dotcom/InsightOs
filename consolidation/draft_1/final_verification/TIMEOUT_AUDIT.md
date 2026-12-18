# Timeout Audit

## Scope and repository state

The audit was performed against branch `integration/langgraph-acceptance` at HEAD `2086f336e5b6ca2cfebe1eee418a7f9fa31cad33`.

Source was independently inspected; the CSV register was not used as the sole evidence.

## Executive result

Most operational timeout values in the timeout implementation changed by exactly 300 seconds or 300,000 milliseconds. The reported keep-alive and graceful-shutdown changes were also changed by 300 seconds, but these are not operation deadlines and the task required that such changes be justified rather than silently retained.

The timeout chain is aligned in nominal upper bounds:

- Vite upload 1200 s
- Vite proxy 1260 s
- analytical model TaskBudget 1200 s
- workflow task maximum 600 s
- browser execution maximum 600 s
- SQLite pool/busy 330 s / 330000 ms
- PostgreSQL pool 310 s
- PostgreSQL statement budget 315 s

However, upstream/downstream alignment has a 1200-second model budget and a 600-second workflow/task bound. This means a workflow task or browser task may expire while the provider/model could still be within budget. The workflow task maximum is the downstream execution envelope, while provider budgets are separate deadlines; no false success was observed in code inspection, but end-to-end live propagation remains unverified.

## Inventory by category

1. Model inference/request deadline: LLM 660/1200 s, Everyday Chat 390 s, analytical 1200 s, lightweight/routing/conversation/presentation/verification/live-test 660 s.
2. HTTP client request timeout: Ollama/httpx request and stream deadlines use model settings.
3. HTTP connection timeout: httpx timeout object; provider ConnectTimeout and PoolTimeout map to unavailable/not-dispatched states.
4. Database connection timeout: SQLite 330 s and PostgreSQL pool 310 s.
5. Database statement/query timeout: PostgreSQL 315 s statement_timeout.
6. PostgreSQL lock timeout: unchanged 5 s.
7. Redis connection/socket timeout: 303 s in worker and Docker health command.
8. Worker execution deadline: workflow/task 600 s maximum and 360 s default.
9. Workflow/task execution deadline: 600 s maximum, 360 s default.
10. Reverse-proxy request timeout: Vite proxy 1260 s and API/server request 1200 s.
11. Uvicorn/application request timeout: keep-alive/graceful shutdown 305 s.
12. Frontend API/request timeout: Vite proxy and upload.
13. Browser automation timeout: default 310 s, probe 302 s, maximum 600 s.
14. Health-check timeout: Docker health request 303 s and healthcheck timeout 305 s.
15. Keep-alive duration: Ollama keep-alive unchanged; Uvicorn changed from 5 to 305 s.
16. Graceful shutdown duration: Uvicorn changed from 5 to 305 s.
17. Polling interval: Docker interval 10 s unchanged.
18. Retry interval: model retry initial/max delay unchanged.
19. Heartbeat interval: unchanged where present.
20. Lock/lease duration: PostgreSQL lock_timeout unchanged at 5 s.
21. Resource limits/concurrency: unchanged admission and concurrency limits.

## Incorrect or questionable changes

| Finding | Evidence | Severity |
|---|---|---|
| Uvicorn keep-alive changed by +300 s | `backend/Dockerfile:16`, `backend/app/windows_launcher.py:25` | Incorrect/needs correction |
| Uvicorn graceful shutdown changed by +300 s | `backend/app/windows_launcher.py:26` | Incorrect/needs correction |
| Docker healthcheck values changed by +300 s | `docker-compose.yml:49-51,72-74` | Not justified as a deadline if described as healthcheck timeout; verify intended operation |
| Browser probe timeout raised to 302 s | `frontend/src/execution.js:202` | Questionable: browser capability probe should remain short |
| Lock timeout unchanged at 5 s | `backend/app/agent/account_budget.py:26` | Correctly excluded |
| Ollama keep-alive unchanged | `INSIGHTOS_OLLAMA_KEEP_ALIVE`, Everyday Chat keep-alive | Correctly excluded |
| Retry intervals unchanged | `AgentSettings.retry_initial_delay_seconds`, `retry_max_delay_seconds` | Correctly excluded |

The keep-alive/graceful-shutdown values are connection lifecycle controls, not operational request deadlines. Adding 300 seconds is not supported by the stated `new = previous + 300 seconds` operational rule. Docker healthcheck timeout/frequency semantics also should not be assumed to follow request timeout semantics.

## Migration

Migration `f44a1b2c3d4e_raise_workflow_task_timeout_bound.py`:

- Upgrade drops `ck_workflow_tasks_timeout_bounds` and recreates it with `timeout_seconds BETWEEN 1 AND 600`.
- Downgrade recreates it with `BETWEEN 1 AND 300`.
- No unrelated schema changes.
- Source and model constants agree on 600 seconds.
- SQLite upgrade/downgrade behavior for this migration was not reached in the isolated migration chain because predecessor migration `e83c9a7f42d1` emits PostgreSQL `ALTER COLUMN ... TYPE` syntax unsupported by SQLite.
- PostgreSQL end-to-end migration execution was not possible because PostgreSQL/Docker Compose was not running.

## Chain and cancellation

The provider implementation applies total request deadlines and stream deadlines. Model queue acquisition uses the bounded request timeout and propagates provider queue timeout. Workflow retries, task state reconciliation and replay/idempotency logic are represented in unit tests, but live restart evidence was not executed.

## Verification conclusion

The timeout implementation is partially verified. Source/unit evidence passes, but incorrect keep-alive/graceful-shutdown and health/probe changes remain, and live chain/recovery evidence is absent.

