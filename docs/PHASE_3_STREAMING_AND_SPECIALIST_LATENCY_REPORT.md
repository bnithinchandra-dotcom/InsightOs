# InsightOS Phase 3: streaming and specialist latency

## Status

Stage A was completed from the `integration/langgraph-acceptance` checkout. No streaming,
concurrency, residency, model-routing, or prompt behavior was changed during this stage.

## Initial Git state

- Branch: `integration/langgraph-acceptance`
- HEAD: `2007af24a80fde574c507de2b9946b490ee941c9`
- Existing tracked modifications and untracked files were preserved.
- No branch, commit, push, merge, rebase, reset, clean, stash, service, Docker,
  database migration, model download, or live inference operation was performed.

## Existing execution architecture

The assistant chat path is:

1. React submission creates or reuses a conversation.
2. The frontend POSTs to `POST /api/v1/chat/conversations/{conversation_id}/messages`.
3. FastAPI authenticates the account and verifies conversation, project, dataset,
   and ownership scope.
4. The API acquires a per-conversation processing lease and stores the user message
   and running workflow in a transaction.
5. The runtime executes:
   - deterministic greeting or inspection routes,
   - automatic dashboard handling,
   - or the orchestrator, slim orchestrator, specialist graph, tools, and model router.
6. The model router serializes model generation through one process-wide lock.
7. Ollama receives a buffered `stream=false` chat request with `keep_alive=0`.
8. The runtime validates model output, applies bounded repair where applicable,
   and validates tool and analytical evidence.
9. The API commits the assistant message, workflow state, provenance, and
   conversation status in a final transaction.
10. React replaces its loading state only after the complete JSON response arrives.

Relevant implementations include:

- `backend/app/agent/api.py`
- `backend/app/agent/runtime.py`
- `backend/app/agent/orchestrator.py`
- `backend/app/agent/slim_orchestrator.py`
- `backend/app/agent/langgraph_orchestrator.py`
- `backend/app/agent/model_router.py`
- `backend/app/agent/providers.py`
- `backend/app/agent/model_lifecycle.py`
- `backend/app/agent/contracts.py`
- `backend/app/agent/account_budget.py`
- `backend/app/agent/model_budget.py`
- `frontend/src/api.js`
- `frontend/src/ConversationWorkspace.jsx`
- `frontend/src/ConversationComposer.jsx`

## Buffered response contract

The Ollama provider explicitly sets `"stream": false` and advertises:

- `text_generation`: supported
- `tool_calling`: supported
- `structured_output`: supported
- `streaming`: unsupported

The provider returns a complete `ModelResponse` containing usage and timing telemetry.
The router can then repair or replace incomplete model results where existing validation
permits it. The chat API does not expose model JSON, tool proposals, hidden reasoning,
or analytical drafts.

For plain chat, forwarding raw Ollama tokens would not be safe by itself because a final
reply can be malformed, truncated, rejected by response validation, or repaired during
generation. Plain chat therefore needs an explicit provisional-text policy approved before
draft text is exposed. Analytical, dashboard, forecasting, anomaly, and tool-driven
responses must remain fully internal until evidence and response validation succeed.

## Streaming findings

No genuine end-to-end assistant stream exists today.

Safe characteristics:

- Ollama's chat API can expose incremental transport chunks.
- FastAPI and frontend infrastructure can support a fragmented event stream.
- Existing queue, lifecycle, validation, persistence, and budget state can be
  wrapped in typed events.
- Final messages must remain hidden until final persistence succeeds.

Unsafe characteristics:

- Raw model JSON can contain hidden reasoning or tool-selection payloads.
- Raw text can be incomplete or later repaired.
- Tool and analytical drafts can be unvalidated.
- A browser disconnect must not be interpreted as successful cancellation unless
  the underlying execution is actually stopped or detached safely.
- Retrying or reconnecting must not create duplicate user or assistant messages.

## Recommended typed event protocol

The future protocol should use only server-authoritative events:

```text
status       Generation state changed.
progress     An existing measured or semantically supported stage completed.
text_delta   Only plain, finalizable text may use this event after policy approval.
tool_started Tool execution has started; only the public tool label is sent.
tool_completed Tool execution completed; no raw tool payload is sent.
validation   Final response or evidence validation began or completed.
completed    A final, persisted, account-visible response is ready.
error        A validated public error code and message are available.
cancelled    Execution was actually cancelled or superseded.
```

Events must include:

- Event identifier
- Conversation identifier
- Workflow identifier
- Monotonic sequence number
- Event type
- Safe public payload
- Timestamp

The protocol must enforce:

- Maximum event count
- Maximum event size
- Maximum total output size
- Bounded line and network buffers
- Malformed-line handling
- Missing-final-event handling
- One terminal event
- Duplicate-send protection
- Authentication and ownership at stream establishment

## Cancellation and recovery design

The conversation processing lease and workflow state already provide a
supersession mechanism. A future stream must distinguish:

- Client abort: network disconnection only; underlying work may continue.
- User cancellation: execution and persistence should be stopped when safe.
- Superseded request: newer request replaces an older generation.
- Tool cancellation: scheduled or graph work must cooperate with existing futures.
- Persistence failure: no completed event may be sent.

Underlying provider, model lease, account budget, and conversation processing state
must be released on success, failure, timeout, disconnect, and explicit cancellation.
No incomplete assistant message may be exposed as a successful response.

## Current latency bottlenecks

Existing measured observations are documented in
`docs/NORMAL_AI_RESPONSE_LATENCY_REPORT.md` and
`docs/FIRST_RESPONSE_LATENCY_OPTIMIZATION_REPORT.md`.

Observed categories:

- Exact greetings use deterministic responses.
- Dataset count and overview requests can use deterministic evidence paths.
- Ordinary model-backed plain chat remains dominated by:
  - inference queue or incumbent-work waits,
  - cold Ollama runner and model loading,
  - prompt evaluation,
  - token generation,
  - response validation and persistence.
- Specialist graph initialization and checkpoint timing are not yet isolated.
- Queue wait is generally under one millisecond in quiet Phase 2 samples.
- The same 8B model was measured with 6.22 GiB allocated at 8192 context and
  9.64 GiB allocated at 32768 context. These are Ollama allocations, not system-RAM deltas.
- Immediate unload remains in effect.

## Specialist workflow benchmark plan

No live specialist graph benchmark was run in this Stage A pass.

The next benchmark harness should cover:

- Dataset profiling
- Data cleaning
- Preprocessing
- EDA
- Schema discovery
- Analytics
- Forecasting
- Anomaly detection
- Dashboard generation
- Multi-step tool workflows

Each run must collect separate stages for:

- Authentication
- Request preparation
- Model selection
- Queue wait
- Model load
- Prompt evaluation
- Token generation
- Tool scheduling
- Tool execution
- Specialist graph initialization
- Graph invocation
- Checkpoint reads and writes
- Evidence validation
- Response validation
- Persistence
- End-to-end total

Nested timings must not be treated as additive. `Server-Timing` and metadata timings
must be reported with overlapping stages identified.

Use synthetic data, an isolated account, sequential requests, one model and prompt per
comparison, stable context and host conditions, cold/warm labels, and enough repetitions
for median and range.

## Cold versus warm loading

No warm residency experiment was performed or enabled.

The existing immediate unload policy remains unchanged. A warm-versus-cold experiment
requires separate approval and must document exact model, prompt, context, repetition count,
memory measurements, stop conditions, rollback, and host isolation.

## Stage A baseline tests

The following command passed before Stage A documentation:

```powershell
Set-Location "C:\Users\NITHIN\Desktop\InsightOs\New folder\InsightOs-acceptance"
$env:PYTHONPATH = "backend"
python -m pytest backend/tests/test_agent_api.py backend/tests/test_agent_runtime.py backend/tests/test_agent_model_lifecycle.py backend/tests/test_agent_model_router.py backend/tests/test_account_model_budget.py backend/tests/test_hardening.py -q --tb=short
```

Result:

- **158 passed**
- **28 subtests passed**
- **0 failed**

The frontend suite was not changed and was not rerun for this architecture-only stage.
Provider doubles and lifecycle fixtures are behavior tests, not live performance evidence.

## Stage B recommendation

Implement the smallest safe foundation only:

1. Add a typed `AssistantStreamEvent` contract.
2. Add provider-level stream capability and bounded mocked chunk parsing.
3. Do not expose provider chunks until plain-chat provisional-text policy is approved.
4. Add a progress/status response abstraction for queue, tool, validation, and completion
   stages that are supported by existing code.
5. Add a frontend SSE or fetch-stream reader behind an opt-in API method.
6. Preserve the existing buffered endpoint until end-to-end stream tests pass.
7. Add cancellation and disconnect tests before replacing the default chat path.

Live Ollama streaming and specialist workflow benchmarking remain blocked until they can
run in an isolated environment without interfering with the user's active preview.

## Known limitations

- No real first-token measurement exists.
- No live specialist graph timings exist.
- No live warm model residency sample exists.
- No cross-device validation exists.
- No live end-to-end stream is available.
- Existing UI status feedback is truthful progress feedback, not token streaming.
