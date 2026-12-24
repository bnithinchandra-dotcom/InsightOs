# Timeout correction report

Branch `integration/langgraph-acceptance`, HEAD `2086f336e5b6ca2cfebe1eee418a7f9fa31cad33`. Existing tracked changes and untracked files were preserved. No commit, model, dataset, training artifact, or manifest was changed.

## Corrections

| Control | Prior | Now | Reason |
|---|---:|---:|---|
| Container Uvicorn keep alive | 305 s | 5 s | Idle connection lifetime is separate from inference. |
| Container Uvicorn graceful shutdown | 305 s | 5 s | Process shutdown is separate from inference. |
| Windows Uvicorn keep alive and graceful shutdown | 305 s each | 5 s each | Same lifecycle controls. |
| Browser capability probe | 302 s | 2 s | A capability check must respond promptly; browser task limit remains 600 s. |
| Backend health HTTP request / Docker health limit | 303 / 305 s | 3 / 5 s | Health diagnostics must be responsive. |
| Worker Redis ping connection/socket / Docker health limit | 303 / 303 / 305 s | 3 / 3 / 5 s | A Redis ping is a health diagnostic. Operational Redis client timeouts in `worker/app/main.py` remain 303 s. |
| Git revision subprocess | 302 s | 2 s | `git rev-parse HEAD` is a local metadata lookup, not a long running task. Failure returns `None`. |

The CSV register records every corrected row and its reason. Operational provider, HTTP, database, workflow, worker, and browser execution deadlines were retained.

Backend failure triage also corrected Windows hardware reporting with `shutil.disk_usage` and a guarded WSL probe. Three symlink tests now skip only when Windows reports missing symlink privilege (WinError 1314); their assertions still run where symlinks can be created.

## Nested deadline finding

The 1200 s analytical provider budget can exceed the 600 s workflow task and browser execution caps. `workflow_execution.py` admits task timeouts only through 600 s; `task_execution.py` creates a task deadline and checks it before and after an operation. A blocking operation can still run beyond the deadline before its post operation check. Browser execution terminates its worker when its timer fires. The PostgreSQL request graph in `request_admission.py` invokes the graph synchronously and persists its final response in `_finish`; there is no enclosing request deadline check there before persistence. Interrupt and resume use a durable checkpoint, but no shared absolute deadline was found across request, workflow, provider, and resumed invocation. Thus the intended hierarchy should be: request absolute deadline ≥ task allocation ≥ provider call, with remaining time passed into each child and checked again before final persistence. The current code does not establish that invariant. Raising either 600 s cap alone would not fix cancellation or late persistence. This remains an acceptance blocker requiring an explicit deadline design and live verification.

## Verification

| Command | Result |
|---|---|
| `npm test -- --run` in `frontend` | 139 passed, 19 files; exit 0 outside process sandbox |
| `npm run build` in `frontend` | exit 0 outside process sandbox |
| `npm run lint` in `frontend` | exit 0; four warnings |
| `.\\.venv\\Scripts\\python.exe -m compileall -q backend` | exit 0; could not list a preexisting `.pytest_cache` directory |
| `docker compose config --quiet` | exit 0 |
| `.\\.venv\\Scripts\\python.exe -m pytest -q --tb=short backend/tests backend/training/finetuning/tests backend/training/reference_eda/tests` with `PYTHONPATH=backend;backend/training/finetuning/src` | 1514 passed, 16 skipped, 13 failed; exit 1 |
| `.\\.venv\\Scripts\\python.exe -m pytest -q backend/tests` | 1393 passed, 12 skipped; exit 0 |
| `.\\.venv\\Scripts\\python.exe -m pytest -q backend/tests/test_timeout_hardening.py backend/tests/test_agent_api.py backend/tests/test_agent_model_router.py backend/tests/test_langgraph_orchestrator.py backend/tests/test_workflow_execution.py backend/tests/test_eda_api.py` | 154 passed, 1 skipped; exit 0 |

Initial restricted frontend test and build attempts exited 1 with Vite `spawn EPERM`; reruns outside that process sandbox passed. An initial restricted backend run was interrupted after fixture permission failures; the definitive rerun is recorded separately.
