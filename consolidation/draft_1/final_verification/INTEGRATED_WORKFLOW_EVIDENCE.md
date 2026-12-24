# Integrated workflow evidence

## Intelligent default overview

A read-only investigation of the reported Dataset1 browser conversation found three optional clarification turns in workflow `b76e735c7ed58f3d93af9b5883620ca3`. The workflow was admitted for dataset 35 and file 35. After the user's sales clarification and subsequent confirmations, the saved plan proposed `list_files` with dataset 3. The request scope guard blocked the proposal before execution. A separate message describing the desired answer style entered backend clarification and failed with an invalid or truncated clarification response. Dataset 31 was not the source of this reproduction.

The default summary path now retrieves metadata for the admitted dataset and file before model planning. The Orchestrator chooses a table and fields from the observed schema. Dataset and file identifiers stay under backend control. An invalid optional clarification or plan falls back to the verified schema. The existing EDA engine stores numeric, categorical and date measurements and eligible group, relationship and quality evidence with its source and configuration. The final view renders only verified figures and lets validated interpretation priorities order columns. Presentation failure leaves committed evidence available as a partial response.

The overview analyzes one table and up to 16 columns per request. It reports available table and column coverage. Supplementary exploratory comparisons are bounded to 50,000 rows. Missing evidence, unverified topical focus and omitted coverage are disclosed. Explicit statistical requests continue through their existing registered paths.

| Gate | Status | Evidence |
|---|---|---|
| Reported request and sales continuation | VERIFIED | Controlled request-graph regressions cover the exact first request, the saved misspelling and the corrected sales wording, including a continuation of the original request. The planner's optional questions and foreign scope cannot change the admitted file. |
| Deterministic dataset-adaptive overview | VERIFIED | Parquet and normalization fixtures cover commerce, student performance, finance, employee and categorical-only data. The engine verifies and computes missing and duplicate counts, label variants, typed date coverage, numeric outliers, correlations and group means where supported. |
| Persistence and replay | VERIFIED | Guarded PostgreSQL fixture uploads and normalizes synthetic data, runs the real EDA engine, and asserts one persisted EDA analysis and one assistant message across identical request replay. A controlled presentation-timeout case preserves the same evidence with partial status. |
| Local model probe on a student fixture | VERIFIED | Qwen3 8B selected Math Score, Attendance and Grade from synthetic metadata in 18.35 s without planner fallback. The real deterministic EDA engine analyzed five synthetic rows. Qwen3 4B Instruct selected eight validated finding IDs in 34.10 s. Qwen3 0.6B returned a validated completed presentation status in 4.71 s. These were isolated local calls without application database writes. |
| Separate Everyday Chat | VERIFIED | Qwen3 1.7B completed an ordinary fixture message in 5.64 s without tool results or account writes. |
| Authenticated browser Dataset 31 and follow-ups | BLOCKED | No browser surface was available to automation. No new original workflow was created. |

Regression results were 1,479 passed, 20 skipped and 768 passed subtests in the default full backend suite, 118 passed and 18 passed subtests in the focused final rerun, 21 passed in guarded disposable PostgreSQL, and 142 passed in the full frontend suite. No failures remained in these runs. The earlier full backend run detected an EDA tool-schema change that conflicted with frozen fixtures. The final implementation enables overview mode from verified server context and leaves the registered model tool contract unchanged.

## Frontend restoration and authentication

| Gate | Status | Evidence |
|---|---|---|
| Vite and backend proxy | VERIFIED | Port 5173 serves the app and Vite JavaScript entry; the backend's health checks pass through the proxy and a protected route returns 401 without a session. [Environment recheck](CURRENT_ENVIRONMENT_IDENTITY.md) |
| Existing authenticated browser session | BLOCKED | Computer Use exposed no browser. The in-app browser, Chrome and Edge were unavailable through its browser entry points. No authenticated workspace or browser-rendered sign-in screen was observed. |
| Dataset 31, follow-ups and dashboard | BLOCKED | No authenticated submission was made. No acceptance conversation, request, workflow, tool execution, assistant response, dashboard or revision was created. Dashboard reload, replay and stale conflict remain open in the browser. |
| Integrated four-role inference | BLOCKED | Backend discovery confirmed installed tags. No production model calls were made for an authenticated workflow in this run. |

The frontend request helper uses same-origin relative URLs with `credentials: 'include'` and the application request header for mutations. The backend login implementation issues an HttpOnly, SameSite Strict session cookie scoped to `/api/v1`. The running backend has its Secure flag enabled. Source and container configuration verified these settings. Cookie issuance and browser acceptance require a successful sign-in.

## Previous verification

The earlier verification ran before the frontend was restored. [Environment recheck](CURRENT_ENVIRONMENT_IDENTITY.md)

| Gate | Status | Current evidence |
|---|---|---|
| Dataset 31 setup | VERIFIED | Read-only SQL found Ready file 31. Backend-side MinIO stat verified the raw object. [Environment identity](CURRENT_ENVIRONMENT_IDENTITY.md) |
| Authenticated Dataset 31 analysis and follow-ups | BLOCKED | Original browser workflow was not submitted. There are no new original-stack request, execution or assistant IDs to report. |
| Live dashboard and progress | BLOCKED | Frontend component verification passed 25 tests with `npm.cmd test -- --run src/ConversationWorkspace.test.jsx` from `frontend`. The first launch failed with `spawn EPERM` and succeeded outside the sandbox. Browser creation, revision, reload, replay and stale conflict remain open. |
| Four assigned model tags | VERIFIED | Backend discovery returned all four installed tags. [Environment identity](CURRENT_ENVIRONMENT_IDENTITY.md) |
| Four-role integrated workflow | BLOCKED | There is no complete authenticated execution. Historical successful role probes remain in [Final implementation evidence](FINAL_IMPLEMENTATION_EVIDENCE.md). |
| Controlled model and workflow regressions | PARTIALLY VERIFIED | `.venv\Scripts\python.exe -m pytest -q --tb=short backend/tests/test_agent_model_router.py backend/tests/test_request_workflow.py backend/tests/test_langgraph_orchestrator.py -p no:cacheprovider` returned 138 passed, 1 skipped and 17 passed subtests. The skipped test was the opt-in P90 probe. The controlled tests use provider and workflow fixtures. The full requested fault cross-product remains open. |
| Live Analytics Specialist fixture | VERIFIED | `test_live_p90_relevance_probe` passed in 27.80 s against local Qwen3 4B Instruct. It accepted P90 4.6 from supplied evidence. The test uses fixture execution identity `live-p90-execution`, with zero engine executions, assistant messages and dashboard writes. |

To reproduce the live probe in PowerShell set `INSIGHTOS_RUN_LIVE_PROBE=1`, `INSIGHTOS_LLM_PROVIDER=ollama`, `OLLAMA_BASE_URL=http://127.0.0.1:11434`, `INSIGHTOS_LLM_MODEL_ANALYTICS=qwen3:4b-instruct`, `INSIGHTOS_OLLAMA_KEEP_ALIVE=0` and `NO_PROXY=127.0.0.1,localhost` in the test process. Run `.venv\Scripts\python.exe -m pytest -q --tb=short -p no:cacheprovider backend/tests/test_langgraph_orchestrator.py::test_live_p90_relevance_probe`. Three earlier attempts failed during setup or provider access. The first lacked the role mapping. Two attempts with the mapping returned provider unavailable. The successful run used explicit loopback routing and provider selection. These environment settings were scoped to the probe.
