# InsightOS first-response latency

Measured on December 6, 2026 IST in the acceptance checkout, branch `integration/langgraph-acceptance`, HEAD `2007af24a80fde574c507de2b9946b490ee941c9`. The initial working tree contained 70 modified tracked paths and 35 untracked paths. The work used the existing checkout and local preview data services.

## Before and after

The baseline used HTTP against the running preview with an authenticated synthetic account and a new conversation for each prompt. The updated route was measured twice with real authentication, Postgres, and MinIO. The first pass used an isolated ASGI process while the runner was busy. The second pass used HTTP against a temporary loopback backend on the same database after Ollama unloaded the model. The baseline greetings ended in timeouts. These observations do not establish a successful-response speedup ratio or a percentile.

| Prompt | Before, new chat and turn | After over HTTP, new chat and turn | Observed path |
|---|---:|---:|---|
| Hi | 45.470 s | 147.75 ms | Queue timeout before. Completed after with zero model calls and tokens. |
| How are you? | 45.314 s | 134.57 ms | Queue timeout before. Completed after with zero model calls and tokens. |
| Hello | — | 105.00 ms | Completed with zero model calls and tokens. |
| What can InsightOS do? | 46.510 s | — | The baseline timed out in the inference queue. This question still uses the normal assistant. |
| Describe my dataset. | 315.408 s | — | Retrieved structured evidence and returned a partial response after a verification model timeout. No repeat inference after the change. |
| Show me the top 10 records. | 1,046.28 ms | 748.71 ms | Both calls completed the registered inspection path with matching tool activities and zero model calls. One sample per version. |
| Build a dashboard based on total fee paid at different states | — | 657.35 ms | Completed against a synthetic normalized CSV through the existing deterministic dashboard route. |

The `Hi`, `How are you?`, and capability-question baselines each attempted one routed model call. All three spent about 45.01–45.02 seconds waiting for the generation lock, with zero Ollama completions and no prompt token counts. Ollama was serving another request during these observations. Its residency alone did not make the slot available.

| Updated turn | Auth | Greeting classification | Request preparation | Execution | Validation | Persistence | Measured request |
|---|---:|---:|---:|---:|---:|---:|---:|
| Hi | 12.52 ms | 0.04 ms | 21.94 ms | — | — | 32.11 ms | 81.01 ms |
| How are you? | 18.93 ms | 0.09 ms | 21.37 ms | — | — | 23.14 ms | 73.60 ms |
| Hello | 12.57 ms | 0.03 ms | 17.57 ms | — | — | 20.53 ms | 61.13 ms |
| Top records | 11.72 ms | 0.05 ms | 59.49 ms | 556.27 ms | 0.12 ms | 61.32 ms | 698.70 ms |
| Automatic payments dashboard | 17.09 ms | 0.04 ms | 125.05 ms | 175.32 ms | 0.17 ms | 182.00 ms | 548.74 ms |

The ASGI pass while the runner was busy returned `Hi` in 525.64 ms, `How are you?` in 165.12 ms, and `Hello` in 138.89 ms including chat creation. The `prepare` stage covers ownership, locking, and database preparation. The normal route also records the initial transaction in `prepare`. Its `persist` stage covers the final transaction. The `execute` stage includes deterministic tool work or orchestration and provider calls. These measurements do not split LangGraph compilation, per-tool wall time, or Ollama TCP connection time into separate values. Elapsed request time also includes dispatch and response serialization outside the timed route. A Chrome run using intercepted API responses measured 8.4 ms from clicking Send to the conversation creation fetch and 37.8 ms to the first message fetch. After the approved preview restart, a separate Chrome test with real responses through Vite showed the complete `Hi` reply 409.60 ms after Send. Ollama stayed unloaded.

## Greeting route

Previously, a greeting acquired the conversation lease, fetched history, inspected the scoped file list where applicable, scanned for pending workflows, committed a running workflow, and entered the assistant runtime. A plain greeting could reach the model router and its inference queue. The unscoped plain-chat path does not require the specialist LangGraph, so graph compilation does not explain the observed greeting waits.

An exact standalone greeting on the first turn now returns a small deterministic reply after authentication and conversation, project, and dataset access checks. Mixed prompts such as “Hey, how many missing values are there?” stay on the normal route. A single transaction records both messages and a completed workflow record to preserve the chat API contract and history. The greeting uses no model budget, checkpoint state, dataset contents, file lookup, or tool discovery. The conversation lock and duplicate-send check apply before greeting persistence.

Plain model chat skips building the initial tool catalog and full analytics contract when routing has already established that the model will receive the existing tool-free prompt. Routed model requests still use the same response schema, history policy, and provider settings. Scoped analytical requests keep their existing instructions, tools, and validation.

## Ollama startup and memory

The configured provider is Ollama 0.40.21. The role configuration assigns `qwen3:8b` to orchestration, `qwen3:4b-instruct` to data intelligence and analytics, and `qwen3:0.6b` to presentation. The benchmark observed `qwen3:8b` as the active model. The provider uses non-streaming completion and `keep_alive=0`; the serialized router and lifecycle manager handle generation leases, model switches, and release. Therefore no genuine first-token timing is available at the chat API.

During the baseline interval, Ollama logged cold runner startup durations of 58.95–59.05 seconds and 33.41–33.48 seconds from two separate starts. Earlier runs that evening logged about 22.65–30.32 seconds. These are runner startup observations, separate from inference queue time. The incumbent request that occupied the slot prepared 5,593 prompt tokens, taking 256.32 seconds to process the first 5,120 tokens, and generated around three tokens per second at one observed point. It was a separate request from the greeting baselines.

For the baseline dataset-description request, the first call recorded 20.98 seconds in the queue, 34.08 seconds loading, 158.81 seconds evaluating 3,291 input tokens, and 67.33 seconds generating 247 output tokens. The three existing inspection tools succeeded. The second model call timed out after about 31 seconds during verification. The provider returned no startup or generation breakdown for that second call.

Ollama reported 10,353,901,567 bytes (9.64 GiB) allocated for the resident CPU model at 32,768 context with zero VRAM usage. Windows reported 15.70 GiB visible physical memory and 5.92 GiB free during one contemporaneous sample. These counters use different definitions and are not a measured before/after system RAM delta. No equivalent warm inference sample was collected while the model was busy and immediate unload was in effect. The greeting's elapsed time with the runner busy demonstrates independence from that state, not a warm inference benchmark.

Keep immediate release. Residency could save one cold startup on a subsequent call that actually uses the same model, but it cannot eliminate queue time, prompt processing, or generation. Retaining the measured CPU allocation would carry a substantial memory cost on this machine. A future warm-versus-cold comparison needs the same prompt, model, context, and measured system memory on a quiet host, with explicit approval for a bounded warm-residency probe.

## Repeatable verification

Run from the repository root with the acceptance environment active.

```powershell
$env:PYTHONPATH = 'backend'
python -m pytest backend/tests/test_agent_api.py backend/tests/test_agent_runtime.py backend/tests/test_agent_orchestrator.py backend/tests/test_agent_model_lifecycle.py backend/tests/test_agent_model_router.py backend/tests/test_account_model_budget.py backend/tests/test_workspace_api.py backend/tests/test_hardening.py -q --tb=short
```

The API tests cover greetings with a provider that must never be called, persisted zero usage, scoped ownership, a greeting followed by a model tool turn, mixed greeting and data requests, and existing dashboard behavior. The model lifecycle, router and authentication suites cover on-demand unloading, lease cleanup after a cancelled generation, serialization and queue timeouts, account budget isolation, and session expiry. Provider fakes and lifecycle fixtures in these tests are not model performance measurements. No user-facing cancellation or streaming path was added. The current frontend shows the submitted prompt and a truthful progress indicator before a complete validated response arrives.

Result for the command above: 170 tests and 24 subtests passed.

For a local repeat, authenticate a synthetic account, create a fresh conversation per sample, and time `POST /api/v1/chat/conversations` and `POST /api/v1/chat/conversations/{id}/messages` separately. Use one sequential sample per prompt. Record the response outcome, `Server-Timing`, and `assistant_message.metadata.model_telemetry`. Inspect Ollama residency separately without loading a model.

## Changed files

- `backend/app/agent/api.py` adds exact greeting matching, atomic persistence, and phase timings.
- `backend/app/auth.py` measures the successful authentication dependency for request timing.
- `backend/app/agent/runtime.py` skips unused initial setup for existing plain chat.
- `backend/tests/test_agent_api.py` verifies the greeting route, persisted history, and mixed intent.
- `backend/tests/test_hardening.py` aligns the lock contention assertion with the existing `provider_queue_timeout` error contract.
