# Draft 1 Phase 2 Orchestrator implementation and verification

## Architecture and changes

The durable request graph loads the objective from the owned workflow row and reads completed operations through workflow task references. The previous planner prompt repeated policy, tool schemas, and recent conversation excerpts on each model call. It appended completed tool results and compact EDA evidence before clipping the serialized JSON. Schema-repair messages also added validation diagnostics. The router set context and output limits in Ollama options while the request graph still had paths that could silently clip prompt content.

The replan now sends the original persisted objective with any admitted clarification, admitted conversation/dataset/file scope, the graph stage, a ledger keyed by durable operation references, and the newest supported observation. Older EDA observations retain their verified result and source IDs in the evidence index. Saved analyses can be listed and retrieved through existing authorized tools. The `get_eda_result` tool accepts a column selector for a distinct read of saved statistics. The workflow checks proposed operations against completed task inputs and retains the scheduler's idempotency safeguards. The model still decides among a distinct operation, further retrieval, clarification, completion and an unresolved objective within its registered tool scope. Deterministic engines, review and persistence remain authoritative.

The planner checks required prompt content against one input budget before inference. It reserves 512 units for chat framing and the full requested output allowance. It uses UTF-8 bytes as a conservative bound for the local byte-level tokenizer. The report measures actual Qwen tokenizer tokens separately. Budget exhaustion produces `agent_context_too_large`. The planner keeps at most two complete recent turns on initial planning and omits the transcript on replans. Replans use compact registered capability signatures. A provider timeout in the dataset-overview planner propagates as a failure.

The existing 390-second planner and 1,200-second workflow ceilings remain in place. The monotonic router attempt clock includes generation-lock wait and lifecycle admission. The router passes the remaining deadline to Ollama's async HTTP operation while keeping the buffered `stream: false` response contract. Cleanup has a separate 30-second deadline across residency lookup, unload acknowledgment and verification. The cleanup deadline is a new default chosen to bound the lifecycle overrun documented in Phase 1. If release cannot be verified, the manager retains uncertain residency and checks it before admitting subsequent generation. Telemetry records queue wait, lifecycle admission, provider I/O, cancellation overrun, cleanup timing and failure, total router duration, and the observed lease and residency data. The original provider error remains the primary error if release also fails.

## Read-only result-17 prompt comparison

Read the existing completed retrieval from workflow `6cfc930c5d2c339ccf49581a5f6d6d18` with the PostgreSQL connection defaulted to read-only. The fixture retained analysis 17 and dataset/file 27/27. The before column reconstructs the Phase 1 compacted prompt with its history and full tool schemas. The after column captures the Phase 2 request from the durable graph using an in-memory checkpointer and a model stub. Qwen3 8B tokenizer snapshot `b968826d9c46dd6066d109eabc6255188de91218` encoded the text locally. The full-chat count uses the reproduced Qwen chat framing. Independent section token counts exclude their surrounding labels and need not sum to the whole prompt.

| Section | Before bytes | After bytes | Before tokenizer tokens | After tokenizer tokens |
|---|---:|---:|---:|---:|
| Full serialized chat | 19,148 | 6,665 | 5,574 | 2,217 |
| Message text | 19,068 | 6,585 | 5,561 | 2,204 |
| Tool descriptions and arguments | 4,037 | 694 | 861 | 164 |
| Conversation history | 1,556 | 0 | 366 | 0 |
| Evidence / evidence index | 11,110 | 4,464 | 3,904 | 1,718 |
| Scope, state and action ledger | 45 | 359 | 18 | 119 |

The reconstructed chat was 60.2% smaller by tokenizer count. This reconstruction and the historical provider count of 6,009 describe separate measurements. The captured Phase 2 request used an 8,192-token context limit and a 512-token output allowance.

## Deadline proof and resource sampling

The socket regression served partial HTTP response data on loopback and kept sending bytes faster than the timeout window. The model call and the subsequent unload each had their own deadline. Both server handlers observed the client close the socket while the HTTP body was incomplete. The router reported `provider_timeout`, zero retries, a separate cleanup timeout, and retained uncertain model residency. The existing lease tests exercise exclusion of other generation and unload work while a generation holds a lease.

One controlled socket run measured 0.005 ms queue wait, 83.6 ms lease admission, 515.6 ms provider I/O, 1.2 ms cancellation overrun, 414.4 ms cleanup and 1,016.6 ms total router time. Its attempt and cleanup budgets were 600 ms and 400 ms. Timer dispatch and transport teardown account for small scheduling overruns. This test verifies cancellation of network I/O. Ollama runner termination after a cancelled generation remains unmeasured.

The new sampler records current and peak process RSS, physical memory, swap, CPU and Ollama residency. During the workflow and lifecycle fixture suite, host CPU samples were 24.0–29.7%. Available physical memory was 4.26–4.46 GB out of 16.86 GB. Swap had 33.42 GB free out of 35.70 GB. The pytest worker reached a sampled RSS of 326.66 MB and an OS peak of 326.69 MB, with a sampled peak CPU of 95.7% on the per-process scale. Ollama RSS was 17.54–17.58 MB with no resident model during that fixture run. These samples characterize the controlled workload and host background activity.

Original backend and worker containers sampled 364.8 MiB and 31.57 MiB with 0.14% and 0.00% CPU. Both reported a 7.61 GiB Docker limit. Existing product profiles specify an 8 GB minimum and 16 GB recommendation. The reviewed requirements provide no per-request peak-RSS, swap or throughput acceptance criterion. Residency and concurrency policy follow the existing profiles.

## Preservation

Work began on `insightos-2` at `b63b128c49f38668323c37b3d5ee44f00cae6df9`. The starting worktree already had modified tracked files and extensive untracked evidence. Several pre-existing evidence directories could not be enumerated because of access restrictions. Git work remained unstaged. Before editing, the service check used host listeners and the previous environment record because the sandbox denied access to Docker's named pipe. Approved Docker inspection later confirmed the original backend, worker, PostgreSQL, Redis and MinIO as the `insightos-*` containers. Original PostgreSQL was on loopback port 55438. Windows PostgreSQL instances on ports 5432 and 5433 were outside the test target. The regression runner used isolated `insightos-disposable-*` PostgreSQL 16 containers with temporary data, nonce-named databases and users, and verified database identities.

The first test run had four obsolete mocks that intercepted the synchronous HTTP client. Those tests reached local Ollama with empty-message `/api/chat` requests. Ollama logged three HTTP 200 responses for model loading or residency and one HTTP 400. No generated answer or token count was observed for those calls. I corrected the mocks and switched the deadline proof to a disposable socket fixture. The incident is separate from the controlled live-inference gate.

The original database evidence was read using read-only connections. No writes or EDA reruns against original data, data-service restarts, model downloads, training, staging, commits or pushes were performed.

The final Docker inventory found all five original services healthy with start times at 15:44:59 UTC, before this task. The stalled test's disposable container was removed by exact name after its pytest child was terminated. Its remaining Python launchers were closed by verified command line and PID. The successful rerun's runner removed its own container, and the inventory showed no disposable test containers still running.

## Changed files and regression results

Runtime source

- `backend/app/agent/request_workflow.py`
- `backend/app/agent/tools.py`
- `backend/app/agent/providers.py`
- `backend/app/agent/model_lifecycle.py`
- `backend/app/agent/model_router.py`
- `backend/app/agent/contracts.py`
- `backend/scripts/profile_model_runtime.py`

Tests and fixtures

- `backend/tests/test_request_workflow.py`
- `backend/tests/test_request_admission_postgres.py`
- `backend/tests/test_agent_model_lifecycle.py`
- `backend/tests/test_agent_model_router.py`
- `backend/tests/test_agent_runtime.py`
- `backend/tests/test_agent_streaming_integration.py`
- `backend/tests/test_hardening.py`
- `backend/tests/test_slim_orchestrator.py`

```powershell
$env:PYTHONPATH='backend'
.venv/Scripts/python.exe -m pytest -q backend/tests/test_request_workflow.py backend/tests/test_agent_model_router.py backend/tests/test_agent_model_lifecycle.py backend/tests/test_agent_runtime.py backend/tests/test_hardening.py backend/tests/test_slim_orchestrator.py backend/tests/test_langgraph_orchestrator.py backend/tests/test_agent_token_budgets.py backend/tests/test_agent_engine_tools.py backend/tests/test_agent_streaming_integration.py --tb=short -rs
.venv/Scripts/python.exe -m pytest -q backend/tests/test_request_workflow.py::test_summary_planner_timeout_does_not_fall_back_to_execution --tb=short
$env:PYTEST_ADDOPTS='-vv -o faulthandler_timeout=30'
.venv/Scripts/python.exe backend/scripts/run_disposable_postgres_tests.py
```

- Focused suite before the final summary-timeout test was added: **410 passed, 1 skipped, 103 subtests passed**, 275 warnings, 13.89 seconds. The skipped case was the opt-in live Ollama probe.
- Summary-timeout regression: **1 passed**, 1.89 seconds.
- Disposable PostgreSQL: **27 passed**, 229 warnings, 75.67 seconds. Includes preservation after review and presentation timeouts, distinct operation selection, duplicate suppression, durable replay and subsequent request admission. Earlier passes through the suite exposed a fixture that inspected the old prompt marker. One later run stalled and was terminated before the diagnostic rerun passed.

## Single controlled live inference

The preflight read found no recent running workflow and an empty Ollama residency list. The validation harness sent the captured result-17 replan to local `qwen3:8b` once, with the production attempt budget and 300-second retention. It used a standalone router and in-memory graph fixture to protect original application records. The harness performed no automatic validation repair or tool execution.

| Measurement | Result |
|---|---:|
| Ollama input tokens | 2,225 |
| Ollama output tokens | 242 |
| Queue wait | 0.008 ms |
| Lifecycle admission | 341.8 ms |
| Model load | 18,464.2 ms |
| Prompt evaluation | 68,665.4 ms at 32.40 tokens/s |
| Generation | 65,471.8 ms at 3.70 tokens/s |
| Provider I/O | 153,243.4 ms |
| Total router lifecycle | 153,590.5 ms |
| Explicit cleanup | None invoked under normal 300-second retention |
| Provider finish and retries | `stop`, 0 retries |
| Accepted next action | None. `SlimOrchestratorTurn` rejected the output with a validation error. |

The provider returned a complete response within the deadline. The standalone harness retained the validation error class and telemetry rather than the response body or field-level errors. The exact contract violation is unresolved. The eight-token difference from the offline reconstruction is a difference in prompt rendering or counting. The live count is Ollama's measured count.

During the attempt the host sampled 43.2–98.7% CPU. Available physical memory fell from 3.56 GB to a sampled minimum of 152 MB. Free swap fell from 33.43 GB to a sampled minimum of 31.63 GB. The immediate post-call sample showed 984 MB available and `qwen3:8b` resident. The in-call sampler captured the Ollama parent and app processes but missed `llama-server.exe`. The descendant-aware sampler subsequently measured the resident runner at 678 MB RSS with an OS-reported peak working set of 5.64 GB. Ollama reported 6.68 GB model residency and zero VRAM use. These are separate measurements of working set and residency. One run provides no throughput or hardware-capacity acceptance baseline.

A final read-only check confirmed result 17 remained `Completed` on dataset/file 27/27, the historical workflow remained `failed`, and both historical messages 224 and 225 remained present. The live gate stopped after this attempt.

## Updated acceptance matrix

| Objective | Status | Evidence and remaining limit |
|---|---|---|
| A. Structured planner context | Controlled pass | Preserved objective, scope, verified evidence and backend identities. The byte guard can conservatively decline a prompt that would fit when tokenized. |
| B. Evidence-driven replan | Controlled pass | Result-17 fixture reduced to 2,217 offline chat tokens. Only the latest observation carries findings. Listing and column detail retrieval remain available through registered tools. |
| C. Deadline and cancellation | Controlled pass | Separate deadline and cleanup timings, socket closure, uncertain-residency handling, and lease exclusion verified. Server-side runner cancellation remains unmeasured. |
| D. Workflow correctness | Controlled pass | Durable failure and partial-result handling, duplicate rejection, replay and subsequent admission verified. |
| E. Resource profiling | Measured | Host, container and runner measurements recorded. Live memory headroom reached 152 MB. Workload capacity criteria and live repeatability remain open. |
| F. Regression verification | Pass | Focused and disposable PostgreSQL suites passed. |
| G. Live Orchestrator gate | **Failed** | One 8B inference completed within budget. Its decision failed contract validation. |
| Four-model browser workflow | Blocked by live gate | No 4B or 0.6B live inference or full browser workflow was started. |
| Draft 1 | **Incomplete** | Requires a valid live dynamic decision and the remaining integrated acceptance evidence. |
