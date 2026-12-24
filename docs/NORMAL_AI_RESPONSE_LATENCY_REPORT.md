# InsightOS normal AI response latency

Measured on December 6, 2026 IST on the local Windows preview. The checkout was `integration/langgraph-acceptance` at `2007af24a80fde574c507de2b9946b490ee941c9`, with existing edits in place. [First-response baseline](FIRST_RESPONSE_LATENCY_OPTIMIZATION_REPORT.md)

## Results

Each pass sent one sequential sample per prompt through the authenticated HTTP API with genuine Ollama inference where the path required it. The baseline ran on the existing preview and the updated pass ran on a separate loopback backend using the same local data services and synthetic CSV. Timings include creating a conversation where applicable. Ollama reported no resident models before each request. These are single cold samples, including some timeouts, with no percentile or broad quality estimate.

| Prompt | Baseline | Updated pass | Verified result |
|---|---:|---:|---|
| In one sentence, why do businesses track revenue? | 32.56 s | 24.77 s | Timeout before, substantive answer after. |
| Give one practical example of that. | 40.48 s | 30.37 s | The final preview answered with a retail example. The compact candidate took 24.74 s but asked for unnecessary clarification, so the original follow-up contract was restored. |
| What is the capital of Japan? | 42.54 s | 22.22 s | Both answers named Tokyo. The updated answer was one sentence. |
| How many rows are in my dataset? | 1.86 s | 1.28 s | Formerly interpreted “my” as a column. The updated evidence-backed result reported 3 rows. |
| Describe my dataset. | 315.41 s | 0.78 s | Earlier Phase 1 sample ended partial after a verification timeout. The updated scoped profile reported 3 rows and 2 columns without inference. |
| Build a dashboard based on total fee paid at different states | 0.76 s | 0.41 s | Both passed through the existing deterministic dashboard route. |
| In one sentence, why can revenue rise while profit falls? | 32.88 s | 22.69 s | Timeout before, completed after. This short reasoning question was classified as lightweight. The configured complex-reasoning path was regression-tested with a fake provider. |

The final preview build answered the first revenue question in **18.85 s** through the Vite proxy. Ollama reported 10.53 s of model loading, 2.58 s of prompt evaluation, and 5.21 s of generation for 104 input tokens and 35 output tokens. The model unloaded after the turn. The next question in that conversation returned a relevant retail example in **30.37 s**. The follow-up recorded 10.52 s of loading, 5.86 s of prompt evaluation, and 13.42 s of generation for 134 input tokens and 78 output tokens. The baseline's first question timed out, so the measured follow-ups had different prior responses. The approved preview restart and a live greeting smoke test also confirmed that the greeting still skips Ollama.

## Where the time went

The factual question gives a successful before-and-after pair for the same prompt and model. Compact chat changed the prompt schema and context allocation together, and there was no isolated experiment to attribute the elapsed reduction to either change alone.

| Factual question phase | Baseline | Updated |
|---|---:|---:|
| Authentication | 25.59 ms | 22.20 ms |
| Request preparation | 100.74 ms | 107.07 ms |
| Model selection | Not instrumented | 0.018 ms |
| Inference queue | 0.046 ms | 0.009 ms |
| Model load | 21.30 s | 15.60 s |
| Prompt evaluation | 2.60 s | 2.17 s |
| Generation | 16.53 s | 3.44 s |
| Prompt and output tokens | 91 and 85 | 76 and 19 |
| Generation throughput | 5.14 tokens/s | 5.52 tokens/s |
| Model response validation | Not instrumented | 0.26 ms |
| Route response preparation and size validation | 1.55 ms | 0.13 ms |
| Final persistence | 230.40 ms | 49.84 ms |
| Tool and graph execution | Absent | Absent |

Updated short model-backed calls spent 13.56–16.00 seconds loading in the first updated pass. The generation queue was under 1 ms in both Phase 2 passes. The approximately 45-second queue waits in Phase 1 came from a busy runner and are separate observations. The Phase 1 dataset-description call spent 20.98 seconds queueing, 34.08 seconds loading, 158.81 seconds evaluating its first prompt, and 67.33 seconds generating. Its second model call timed out during verification.

The new `Server-Timing` stages include scheduled tool work, specialist graph initialization and invocation when present, and model response validation. Nested stages overlap the route's `execute` time and must not be added to it. Scheduled tools accounted for 887.33 ms of the updated row-count request and 471.73 ms of the dataset overview. The automatic dashboard records its synchronous work in `execute` and does not use the workflow tool scheduler. No live specialist graph ran in this benchmark, so it provides no graph initialization or checkpoint timing estimate.

## Execution and changes

Ordinary questions use authentication, workflow preparation, the slim orchestrator, the shared generation slot and budget, provider completion, validation, and persistence. The 8B orchestrator handles this route. The configured data intelligence and analytics model is `qwen3:4b-instruct`, and the presentation model is `qwen3:0.6b`. These roles enter only when the specialist workflow calls for them. Plain questions do not invoke the specialist graph. Postgres checkpoint infrastructure is initialized once per process and the specialist graph is compiled with request-specific services, including the owner and workflow scope. There is no evidence that graph reuse would improve plain-chat latency.

- Ollama text chat with no prior messages uses a compact JSON response contract containing the answer, decision, and optional clarification questions. It passes through the existing model-turn and final-response validation, rejects tool and specialist proposals on the tool-free route, and retains bounded repair. Follow-ups use the original contract after the compact candidate failed to provide a requested example in context. Analytical and dashboard prompts also keep their existing contracts.
- Short tool-free requests use an 8,192-token context only when the conservative UTF-8 input bound plus full output and framing reserves fit. Long histories, larger repair requests, and configured complex reasoning keep their normal context allocations. The full retained history remains available to the model.
- A standalone scoped dataset description uses the existing deterministic inspection and claim validator for stored row and column counts. Dataset-wide count questions with wording such as “in my dataset” now resolve the dataset instead of treating the possessive as a column. The normal scope checks, file ambiguity checks, verified evidence, and provenance still apply.
- Model-selection time joins the existing Ollama load, prompt, generation, queue, and token telemetry. No model assignments, generation concurrency, greeting routing, database schemas, or keep-alive settings changed.

## Memory and residency

The 8,192-context runner reported 6,679,691,263 bytes allocated (6.22 GiB) with no VRAM use. The earlier 32,768-context observation for the same model reported 10,353,901,567 bytes (9.64 GiB). These are Ollama allocations, not Windows working-set deltas. Windows reported 15.70 GiB visible physical memory, 7.25 GiB free in a sample between calls, and 0.85 GiB free with the 8,192-context model resident in another sample. Other applications contribute to these figures.

All model-backed timed samples used the existing immediate unload setting. A controlled warm residency comparison requires a separately approved experiment and the same model, prompt, context size, and host conditions for both samples. The observed available memory during inference argues against retaining the runner by default on this host. The current data establishes cold performance and memory allocation only.

## Streaming design

Ollama can stream real newline-delimited chunks, and FastAPI supports streaming responses. InsightOS currently requests one buffered JSON response, validates it, and may repair or retry it before persisting a final message. Forwarding partial model JSON could expose an unvalidated or subsequently discarded reply. The current transport therefore supplies no genuine time-to-first-token measurement. [Ollama chat API](https://docs.ollama.com/api/chat), [Ollama streaming](https://docs.ollama.com/api/streaming), [FastAPI streaming](https://fastapi.tiangolo.com/advanced/custom-response/#streamingresponse)

A streaming implementation would need a bounded asynchronous Ollama reader, a typed event stream from FastAPI, and readers in the frontend. Progress events could report actual state changes such as entering the queue or executing a tool. The final answer event should follow validation and a successful commit. Analytical drafts and reasoning would remain internal. A separate decision is required before allowing provisional text for plain chat. Disconnect handling must cancel or explicitly detach work, account for tokens safely, and release both the model lease and the conversation's processing state.

Required verification includes fragmented JSON, missing final events, cancellation while queued or loading, mid-generation disconnect, normal and malformed tool outputs, contract repair, output and buffer limits, persistence failures, reconnect or duplicate sends, cross-account access, and confirmation that cancelled work releases the inference slot. No streaming redesign was applied.

## Verification and follow-up

The focused test run passed **186 tests and 33 subtests**, covering the compact response contract, context bounds and history retention, unsupported execution claims, verified inspection, greeting regression, specialist graph execution with fixtures, authentication, model budgets, serialized inference, and cancellation cleanup. Mocked lifecycle and graph checks verify behavior and supply no performance measurements.

```powershell
$env:PYTHONPATH = 'backend'
python -m pytest backend/tests/test_agent_api.py backend/tests/test_agent_runtime.py backend/tests/test_agent_orchestrator.py backend/tests/test_agent_engine_tools.py backend/tests/test_agent_model_lifecycle.py backend/tests/test_agent_model_router.py backend/tests/test_account_model_budget.py backend/tests/test_workspace_api.py backend/tests/test_hardening.py -q --tb=short
```

For a repeat, record elapsed time for conversation creation and the message POST, check `Server-Timing` and `assistant_message.metadata.model_telemetry`, and verify the stored answer. Use a synthetic account, the same fixture and prompt order, and one request at a time. Cold model loading remains the largest measured stage of the short factual request. If deeper optimization is needed, measure approved warm residency on a host with headroom and profile known specialist requests separately before changing model routing or verification deadlines.

Changed files include `backend/app/agent/api.py`, `contracts.py`, `model_router.py`, `orchestrator.py`, `runtime.py`, and `slim_orchestrator.py` under the agent package, plus `backend/tests/test_agent_runtime.py` and `backend/tests/test_agent_orchestrator.py`.
