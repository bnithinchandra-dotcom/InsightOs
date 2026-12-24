# InsightOS Phase 3 Stage C2.1 implementation report

## Round 2 correction status

The C2.1 source now includes corrective work for the second independent audit:

- Legacy test workflow/source scope and marked reply quarantine.
- Provider no-dispatch settlement and readable usage telemetry.
- Strict NaN/Infinity rejection.
- Validated Ollama residency census entries.
- Owned disconnect cleanup for settlement and workflow finalization.

These corrections do not establish PostgreSQL, live Ollama or live ASGI repeated-cancel
approval. They are implemented and verified with SQLite and mocks.

## Current implementation after the independent audit

Create an authenticated test conversation with POST /api/v1/chat/stream-test/conversations. Start its metadata-only NDJSON stream by posting the prompt to POST /api/v1/chat/stream-test/conversations/{conversation_id}. The server owns the conversation mode. Normal list, read, send and workflow read paths exclude isolated conversations. Recovering their workflows follows the isolated state machine.

The model slot is shared with buffered calls. Admission, budget reservation and settlement, reply persistence, and failure cleanup use short database transactions. The stream holds the slot through model and transport cleanup. It releases the slot before ledger settlement, reply persistence and terminal delivery. Progress sends inside the slot have a per-send deadline. The account ledger settles independently of reply persistence.

Provider output is checked for valid framing, a completion marker, truncation, presence of text and the persistence byte limit. The stream performs no assistant claim or evidence validation and returns no answer text on the wire. Remaining operational limits and command output are in the audit correction report. The sections below describe earlier revisions of C2.1. [Audit correction report](PHASE_3_STAGE_C2_1_AUDIT_CORRECTIONS.md)


## Scope

Stage C2.1 adds an isolated, authenticated Ollama streaming test route and a concrete
async provider adapter. It does not replace or modify normal assistant chat behavior.

## Initial Git state

- Checkout: `C:\Users\NITHIN\Desktop\InsightOs\New folder\InsightOs-acceptance`
- Branch: `integration/langgraph-acceptance`
- HEAD: `2007af24a80fde574c507de2b9946b490ee941c9`
- Existing user and Codex modifications were preserved.
- No reset, clean, stash, commit, push, merge, rebase, service restart, live database
  mutation, live Ollama request, model download, residency change, or concurrency change
  was performed.

## Concrete Ollama adapter

`OllamaProvider.stream_complete()` was added in
`backend/app/agent/providers.py`.

The adapter:

- Uses `httpx2.AsyncClient`.
- Sends Ollama `/api/chat` with `"stream": true`.
- Sends `"keep_alive": 0`.
- Preserves the exact configured model and account-selected provider settings.
- Uses the bounded `OllamaStreamChunkParser`.
- Uses `OllamaStreamAsyncReader` for deadline, cancellation, and source closure.
- Enforces 512 KB network chunks and 1 MB aggregate input/output limits by default.
- Detects malformed JSON, provider errors, missing completion markers, HTTP errors,
  oversized output, timeout, and cancellation.
- Does not expose hidden thinking or raw provider payloads.
- Preserves the existing synchronous `OllamaProvider.complete()` method.

No change was made to the Ollama provider capability status or normal chat provider
behavior. The provider remains marked `streaming="unsupported"` for the existing public
provider-status contract.

## Opt-in test route

The route is:

```text
POST /api/v1/chat/stream-test/conversations/{conversation_id}
```

It requires the existing `AuthenticatedUser` dependency and therefore reuses:

- Session cookie authentication
- Session expiry checks
- CSRF request-header validation
- Account-header consistency
- Conversation ownership
- Project and dataset access checks

The route:

- Creates a normal user message and running workflow record.
- Acquires the existing per-conversation processing lease.
- Rejects active recent processing leases with HTTP 409.
- Acquires the existing process-wide generation lock.
- Uses `account_generation(owner.id)`.
- Uses `process_model_lifecycle(...).async_generation_lease(...)`.
- Streams only public NDJSON events.
- Persists the assistant response and completes the workflow.
- Clears the processing lease after success or handled failure.

It is separate from
`POST /api/v1/chat/conversations/{conversation_id}/messages`.

## Public event contract

The route emits:

- `status/request_accepted`
- `progress/waiting_for_inference`
- `progress/model_execution_started`
- `progress/first_provider_chunk`
- `progress/provider_complete`
- `progress/output_checks_passed`
- `completed`
- `error`
- `cancelled`

The NDJSON response carries metadata only. The route persists the bounded reply
in conversation storage and sends no provider text over the stream.
`output_checks_passed` means the provider sent a completion marker, the reply
contains non-whitespace text, and its UTF-8 size fits the persistence limit.
The normal assistant's response, claims, and evidence validation do not run here.

The successful `completed` event is emitted only after:

- The assistant message is added
- The workflow is completed
- The conversation processing lease is cleared
- The database transaction commits

## Focused lock correction

The isolated route uses non-blocking attempts on the existing process-wide
semaphore with an asynchronous wait of at most 20 ms between attempts, bounded
by the original queue timeout. Successful acquisition and assignment to the
request's local ownership flag occur without suspension. Inference stays
serialized with buffered chat.

The ASGI response listens for disconnect even while the provider is silent
and explicitly closes its iterator when transport ends. The async Ollama
adapter closes the reader, HTTP response, and client under cancellation shielding.
The lifecycle manager waits for threaded entry and exit to finish. If entry
completes during cancellation, it exits the lease before the semaphore is
released. The conversation token is cleared only when it still matches the
request, and finalization checks the workflow remains running before changing it.

The correction touched the isolated route in `backend/app/agent/api.py`, the
async lease in `backend/app/agent/model_lifecycle.py`, async Ollama cleanup in
`backend/app/agent/providers.py`, and the route and lock tests in
`backend/tests/test_agent_streaming_integration.py`.

## What is not enabled

- No default chat UI integration
- No front-end incremental rendering
- No visible token streaming
- No `text_delta`
- No live Ollama benchmark
- No live TTFT measurement
- No global streaming capability
- No model residency or concurrency change
- No normal endpoint replacement
- No model role or name substitution

## Previously reported C2.1 test evidence

### C2.1 provider and route suite

```powershell
python -m pytest backend/tests/test_agent_streaming_integration.py -q
```

Result:

- **16 passed**
- **6 subtests passed**
- **0 failed**

The suite covers concrete stream configuration, fragmented NDJSON, malformed JSON,
completion, cancellation, early close, route success, foreign conversation, and lease
conflict.

### C2.1 plus chat regressions

```powershell
python -m pytest backend/tests/test_agent_streaming_integration.py backend/tests/test_agent_streaming_foundation.py backend/tests/test_agent_api.py backend/tests/test_account_model_budget.py backend/tests/test_hardening.py -q --tb=short
```

Result:

- **93 passed**
- **10 subtests passed**
- **0 failed**

### Full backend suite

```powershell
python -m pytest backend/tests -q
```

Result:

- **1149 passed**
- **4 skipped**
- **653 subtests passed**
- **0 failed**

## Remaining live behavior

No live Ollama HTTP stream was run. No real TTFT, provider stream timing, browser
disconnect, or live persistence interruption was verified. Stage C2.2 or live
experiments require separate approval.

The correction commands, results, and skip reasons are in the
[C2.1 test results](PHASE_3_STAGE_C2_1_TEST_RESULTS.md).

## Complete correction audit

The acceptance checkout already contained the cancellation-safe semaphore fix
described above. This audit retained that acquisition design. It added direct
regression coverage for repeated cancellation during threaded lifecycle release
and preserved the shared buffered and streaming generation gate.

The initial and final HEAD were `2007af24a80fde574c507de2b9946b490ee941c9`
on `integration/langgraph-acceptance`. Both working-tree snapshots contained
75 modified tracked paths and 52 untracked paths. Comparing SHA-256 hashes
of those paths identified changes only in the eight files listed below.

The parser previously accepted a syntactically complete JSON object at the end
of each network chunk. This treated transport segmentation as record framing
and could accept concatenated records without a newline. The parser now frames
records by newline or EOF. It rejects data after the completion marker, malformed
UTF-8 and escaped surrogate text, and bounds the raw chunk, individual record,
aggregate input, and accumulated text plus thinking independently. The reader
delivers the parsed EOF record and cancels the parser on failure or early close.

The provider uses one monotonic deadline for connection, headers, and reads of
both successful and error bodies. The reader, response, and client still close
in that order. An HTTP response or client close exception is logged by type
and preserves an existing failure or cancellation. Such an exception on an
otherwise successful stream produces a safe provider error.

The route rejects token-limit truncation. Before the assistant transaction it
provides a cancellation checkpoint, then checks again after the flush and before
the synchronous commit. It avoids an async suspension while holding the row
lock. A known cancellation before commit rolls back the assistant, workflow and
token updates together. The owning workflow must still be running. A commit
already entered can finish even if the client disconnects, and a committed
answer is preserved if the terminal event cannot be delivered.

Public event payloads now require scalar metadata, closing the possibility
of nesting private objects in an allowed field such as `message`. Rejecting an
event does not advance its sequence or consume the payload budget. The NDJSON
stream continues to send status and timing only.

Files changed in this audit are `backend/app/agent/api.py`, `providers.py`,
and `contracts.py`, the streaming integration and foundation tests, and the three
C2.1 reports. No frontend files were edited.

C2.2 would require separate approval to verify live disconnect and model
release, measure time to the first provider chunk, and design validated final
answer delivery before connecting the assistant UI to streaming.
