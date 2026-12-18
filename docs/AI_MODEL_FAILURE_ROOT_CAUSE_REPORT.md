# AI model failure root cause report

## Summary

Ollama reached its existing local endpoint and completed inference during the failing dashboard session. The later assistant run hit a provider timeout after a deterministic workflow task failed. The report join was rejected by the existing source-order validator. The browser crash in older history had a separate cause. The React card expected a tool name even though clarification has a different schema. The chat now renders clarification, hides internal traces, and reports failures and unsupported operations in plain language.

## Screenshot evidence

| Evidence | Finding |
|---|---|
| Cleaning request failure | Earlier preview logged TypeError during assistant execution. The historical cleaning repair now passes the authenticated owner to normalization and preprocessing. The exact prompt and downloadable CSV were verified in a prior preview run. |
| Browser source and DevTools messages | The source view and React DevTools notice are normal for the Vite development server. The then-current CSV 422 is resolved separately and was not changed in this batch. |
| Blank screen at StructuredResultCard | A persisted pending_clarification object has type and questions but no tool property. The saved-history regression verifies that this variant can be rendered. |
| Repair card and promised dashboard | The model returned a turn that needed repair. The contract repair path uses bounded attempts and validates the proposed tool and arguments before dispatch. The screenshot does not identify which validation check failed. The chat now displays the actual clarification instead of the promise or repair diagnostics. |
| Unsupported rankings and workflow JSON | The observed request was routed to the inspection-only path in agent/orchestrator.py. That path cannot produce a new ranking. Other deterministic analytics routes exist and enforce their own capabilities. A complete one-file KPI dashboard is not established by these results. |
| Partial analysis, join error and timeout | The API validates source order before executing joins. The preview logged a WorkflowTaskExecutionError and provider_timeout. An invalid join is now terminal for that report attempt, preserving the failure reason and avoiding another generation to explain it. |

## Request lifecycle

1. frontend/src/ConversationWorkspace.jsx submits the draft via frontend/src/api.js. The browser sends an authenticated cookie with the write verification header. A dataset attachment is uploaded and normalized separately before the conversation turn. The UI waits for a completed API response and shows actual preparation states.
2. backend/app/auth.py resolves the session principal. backend/app/agent/api.py validates UserMessageRequest, checks conversation and source ownership, persists the message/workflow and establishes the trusted source scope. Supported cleaning requests use deterministic data_cleaning.py. Remaining messages reach runtime.execute_agent_request.
3. runtime.py selects a task profile and routes the request. The slim structured path validates a bounded response contract and rechecks tool eligibility, scope and proposals before dispatch. Specialist paths use LangGraph with persisted checkpoint identity and the workflow scheduler. Other supported paths can return deterministic data without invoking the model. Post-tool model turns use the verification profile.
4. model_router.py selects the registry role and limits the deadline by the configured and task deadlines. A single generation lock serializes model calls. Queueing and bounded eligible retries share its time budget. providers.py:OllamaProvider.complete sends buffered chat, exact model, and keep_alive=0. The lifecycle lease reconciles model state and releases it on success or failure. This path has no genuine token streaming. Closing a browser session has not been verified to interrupt an active generation.
5. Orchestration and deterministic tools validate results, and the API persists execution and response metadata. ConversationWorkspace handles charts, clarification, downloadable artifacts and verified report actions as distinct result types. Backend diagnostic data remains available for investigation. The transcript does not render diagnostic JSON or internal result cards.

## Provider and timing evidence

Preview configuration points to local Ollama at 127.0.0.1:11434, version 0.40.21. Installed tags include the configured orchestrator qwen3:8b, data intelligence and analytics qwen3:4b-instruct, and presentation qwen3:0.6b. The residency endpoint was empty when checked. The endpoint and tags were reachable without loading a model.

Ollama server.log recorded a successful POST /api/chat at 16:41:14 IST lasting 6m30s. The associated timing lines reported 198.14 seconds of prompt evaluation for 5,133 tokens and 166.06 seconds of generation for 572 tokens. A following POST completed with HTTP 500 at 16:41:47 IST after 30.02 seconds, after runner startup wait messages. The backend recorded provider_timeout. Configuration allows up to 900 seconds for analytical calls, while subsequent verification has a 30-second cap. This is consistent with a post-tool cold-start timeout. Historical logs lack a shared call identifier, so the exact time spent in queue versus model startup and the reason for the HTTP 500 cannot be fully attributed. There are no measured before-and-after latency gains.

No new inference was initiated. Windows reported about 2.67 GiB available, below the existing conservative admission policy. The role mappings, inference concurrency and immediate unload behavior were preserved.

## Changes and verification

- backend/app/agent/runtime.py returns actionable feedback when a report has invalid join order, without calling the model again to explain that failure. Provider failures log workflow ID, task category, timing and safe error code.
- backend/app/agent/model_router.py separates generation-slot timeout from provider timeout.
- frontend/src/ConversationWorkspace.jsx handles saved clarification and unsupported outcomes, hides trace/repair and failed tool cards, and retains verified charts, report actions and downloads. Timeout and queue errors use distinct copy.
- backend/tests/test_agent_runtime.py, backend/tests/test_agent_model_router.py and frontend/src/ConversationWorkspace.test.jsx cover the amended paths.
- Targeted backend pytest suites for runtime, lifecycle, router, orchestrator, LangGraph, multi-dataset analytics API and chat API passed 147 tests and 20 subtests.
- Frontend `npm.cmd test -- --run --maxWorkers=1` passed 88 tests across 13 files. `npm.cmd run build` passed.
- `git diff --check` passed. The checkout reported 61 modified tracked paths and 31 untracked paths, including prior work and this report.

## Remaining work and rollout

The browser is served updated frontend source in the preview. Backend changes require approval to update the preview database for the previously pending cooldown schema and restart its backend. This investigation did not change database schema, providers, datasets, services or model files. A bounded live verification is pending sufficient RAM and authorization where required. The production behavior of long-running cancellation and the completeness of the one-file dashboard feature still need separate verification. Keep strict join validation. A future report planner should construct source order from the selected tables and ask for missing join keys rather than guessing.

Acceptance checkout is integration/langgraph-acceptance at 2007af2. It was dirty on entry and remains dirty with earlier application, test, documentation and training work plus this repair. No Git history or branch changes were made.
