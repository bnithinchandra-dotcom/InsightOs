# Phase 3A.3 full application acceptance

December 22, 2026. **BLOCKED for authenticated acceptance.** The existing backend and recovered Vite frontend are reachable. Browser automation reported no connected browser and no authenticated user session was exercised. End-to-end browser acceptance and live agentic analysis remain pending.

## Repository and repairs

Workspace <local home>/Desktop/InsightOs2, branch insightos-2, HEAD b63b128c49f38668323c37b3d5ee44f00cae6df9. The baseline showed 40 tracked edits plus extensive pre-existing untracked work and inaccessible directories. Existing files and configuration were preserved. No commits, pushes, migrations, or production test writes were made.

- backend/tests/test_qwen3_live_benchmark.py now uses a uniquely named workspace-local directory for the two failing fixtures. Python 3.14's private temporary-directory creation produced WinError 5 even when the temp root was redirected into the workspace. Inherited ACLs with normal workspace directory creation resolved setup and cleanup. Teardown still reports errors.
- backend/tests/test_agent_model_lifecycle.py treats EOF, connection reset, connection abort, and broken pipe on the fixture socket as peer termination. Other I/O errors still fail. The test still requires both sockets to terminate, the original provider timeout to survive, zero retries, bounded cleanup and an unreleased model to remain visibly tracked. No production cancellation logic changed.
- Each of the three repaired tests passed when run individually. The focused eight-file suite passed 329 tests and 62 subtests with one opt-in live test skipped and four warnings.

## Infrastructure and application startup

The original Docker backend on 8000, PostgreSQL on 55438, Redis on 6379, MinIO on 9000–9001, and background worker were healthy. PostgreSQL readiness exited zero, Redis PING succeeded, and MinIO readiness returned HTTP 200. No original service needed restarting. Ollama 0.40.25 answered on 11434 and no models were resident. Read-only alembic current reported f44a1b2c3d4e (head).

Vite was started on 127.0.0.1:5173 with the existing configuration and a process-local proxy target of http://127.0.0.1:8000. The default config loader failed with spawn EPERM. Native config loading started Vite, but a worker import still failed its Windows path-helper subprocess. Running Vite with that helper permitted resolved the failure. The page, main module, execution module, and proxied health endpoint returned HTTP 200. The frontend was left running. No browser rendering claim is based on these HTTP checks.

An empty login payload reached the actual login route through the proxy and returned 422. Unauthenticated workspace, project, and conversation routes returned 401. No password was submitted or recorded. An interactive browser connection and the user's sign-in are required to verify session establishment, refresh, dataset access, persisted results, and logout.

## Runtime and agentic acceptance

Offline workflow and streaming fixtures exercised planner validation, authorized tool and engine paths, durable continuation logic, and delivery boundaries. These are fixture results. No live 8B, 4B, 0.6B, or 1.7B invocation or authenticated production analysis was performed. Existing result retrieval and a browser reload remain unverified.

Read-only TTFT preflight verified the expected Q4_K_M digest and measured 2.52 GiB available against the existing 6.87 GiB cold guard. No cold inference ran. The historical CPU sample remains 18.46 s load, 68.67 s prompt evaluation and 3.70 tokens/s generation with planner validation failure. Current cold/warm times, actual TTFT, assistant arrival, and full workflow latency remain unmeasured. Intel UHD Vulkan discovery is documented in the previous phase. Actual layer allocation, GPU activity, shared-memory effects and performance remain unverified. CPU fallback and all model assignments were preserved.

## Verification commands

The focused suite ran with the repository virtual environment and cache provider disabled:

    .venv/Scripts/python.exe -m pytest -q backend/tests/test_agent_model_router.py backend/tests/test_agent_model_lifecycle.py backend/tests/test_agent_runtime.py backend/tests/test_slim_orchestrator.py backend/tests/test_request_workflow.py backend/tests/test_langgraph_orchestrator.py backend/tests/test_qwen3_ttft_benchmark.py backend/tests/test_qwen3_live_benchmark.py -p no:cacheprovider --tb=line

The three original nodes were run separately with the same interpreter and pytest cache disabled:

    backend/tests/test_agent_model_lifecycle.py::test_ollama_attempt_cancels_socket_and_bounds_failure_cleanup
    backend/tests/test_qwen3_live_benchmark.py::Qwen3LiveBenchmarkTests::test_benchmark_uses_on_demand_immediate_unload_policy
    backend/tests/test_qwen3_live_benchmark.py::Qwen3LiveBenchmarkTests::test_telemetry_check_records_three_snapshots

The restricted broad run recorded 440 passed, 122 subtests passed, one skipped, 62 failures and 51 errors, including Windows temporary-directory permissions and simulated sockets. The targeted EDA and streaming rerun with normal local permissions passed 117 tests and 63 subtests. Frontend checks with the Windows path helper permitted passed 142 tests in 19 files and built 262 modules. Build output was directed away from the existing frontend distribution.

    npm.cmd test -- --configLoader native --pool threads
    npm.cmd run build -- --configLoader native --outDir ../backend/.phase3a3-frontend-build

The expanded backend rerun with normal local permissions passed 573 tests and 139 subtests, with one skip and no failures. It included API authorization, deterministic engine, preprocessing, analytics, EDA, simulated streaming, and hardening fixtures.

    $suite='agent_model_router','agent_model_lifecycle','agent_runtime','slim_orchestrator','request_workflow','langgraph_orchestrator','qwen3_ttft_benchmark','qwen3_live_benchmark','agent_engine_tools','agent_streaming_integration','eda','hardening','preprocessing_api','multi_dataset_analytics_api','agent_api'
    $files=$suite | ForEach-Object {"backend/tests/test_$_.py"}
    .venv/Scripts/python.exe -m pytest -q $files -p no:cacheprovider --tb=line

The isolated PostgreSQL admission and LangGraph checkpoint suite applied migrations to its disposable database and passed 27 tests. The original services remained running.

    .venv/Scripts/python.exe backend/scripts/run_disposable_postgres_tests.py
