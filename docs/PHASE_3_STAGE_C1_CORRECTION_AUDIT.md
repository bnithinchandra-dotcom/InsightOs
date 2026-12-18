# InsightOS Phase 3 Stage C1 correction audit

## Executive finding

The critical discrepancy was real for the **root checkout** but not for the
**acceptance checkout**.

- Root checkout: `C:\Users\NITHIN\Desktop\InsightOs\backend\app\agent\providers.py`
  has the synchronous provider interface and no `StreamingModelProvider`,
  `OllamaStreamAsyncReader`, or `OllamaStreamChunkParser`.
- Acceptance checkout:
  `C:\Users\NITHIN\Desktop\InsightOs\New folder\InsightOs-acceptance\backend\app\agent\providers.py`
  contains all of these additions.

The discrepancy arose because Stage C1 work was performed in the acceptance
checkout, while a tagged/root-file view showed the root checkout. The
acceptance implementation is present in the actual Git diff and is not a
documentation-only fabrication.

## Git state

- Branch: `integration/langgraph-acceptance`
- HEAD: `2007af24a80fde574c507de2b9946b490ee941c9`
- Existing tracked and untracked user work was preserved.
- No reset, clean, stash, commit, push, merge, rebase, service restart, live
  database operation, live Ollama operation, or model download was performed.

The acceptance checkout had a provider diff of 278 changed lines. The changes
include parser, async reader, protocol, and existing telemetry hardening.

## Exact implementation locations

### Acceptance provider implementation

`backend/app/agent/providers.py`

- `OllamaStreamChunkParser`: line 44
- `OllamaStreamAsyncReader`: line 221
- `StreamingModelProvider`: line 281
- `resolve_streaming_provider`: line 288
- `OllamaProvider`: line 674
- Buffered Ollama unload request: line 757
- Buffered Ollama chat request: line 812
- Ollama streaming capability: line 679

The protocol is isolated and backward-compatible in shape:

```python
class StreamingModelProvider(ModelProvider, Protocol):
    def stream_complete(
        self,
        request: ModelRequest,
    ) -> AsyncIterator[OllamaStreamChunk]: ...
```

The resolver is:

```python
resolve_streaming_provider(provider)
```

It returns a provider only if:

- `stream_complete` exists and is callable
- The provider exposes capabilities
- `provider.capabilities.streaming == "supported"`

This makes the abstraction opt-in and prevents unsupported providers from being
accidentally treated as streaming providers.

### Mocked integration tests

`backend/tests/test_agent_streaming_integration.py`

- Fragmented async source and completion: line 22
- Timeout and missing completion: line 37
- Task cancellation cleanup: line 69
- Early consumer close cleanup: line 94
- Post-persistence completed ordering: line 121
- Authentication, foreign conversation, and lease conflicts: line 142
- Provider, validation, and persistence failures: line 154
- Supersession and duplicate terminal handling: line 167
- Opt-in resolver and unsupported capability: line 185

### Stage B parser tests

`backend/tests/test_agent_streaming_foundation.py`

- Complete and fragmented chunks
- Multiple objects in one buffer
- Malformed provider response
- Missing completion
- Provider error
- Chunk and output limits
- Parser cancellation

### Frontend reader

`frontend/src/assistantStream.js`

- Fragmented reader: line 141
- `text_delta` suppression: lines 79 and 97

`frontend/src/assistantStream.test.js`

- The text-delta test verifies no rendering callback: around line 61.

## Discrepancy explanation

The Stage C1 report described asynchronous abstractions as implemented. They are
implemented only in the acceptance checkout. The root checkout is not updated and
contains the original synchronous provider files.

The report was therefore technically inaccurate if “implemented” was interpreted
as a concrete, production Ollama streaming integration. It is accurate as an
isolated provider abstraction and mock parser foundation.

## Reachability and backward compatibility

The implementation is now reachable through:

- `resolve_streaming_provider()`
- `StreamingModelProvider`
- `OllamaStreamAsyncReader`
- `OllamaStreamChunkParser`

It remains backward-compatible because:

- Existing `ModelProvider.complete()` is unchanged.
- Existing providers do not need `stream_complete`.
- The new protocol inherits the existing provider protocol.
- The Ollama provider is still marked `streaming="unsupported"`.
- No model router or chat route calls the stream resolver.
- No existing buffered request behavior changed.

The implementation is not a complete concrete provider integration: no
`OllamaProvider.stream_complete()` implementation exists and no HTTP transport
opens an Ollama `stream=true` response.

## Request deadlines

`OllamaStreamAsyncReader` computes a monotonic deadline in
[providers.py](C:\Users\NITHIN\Desktop\InsightOs\New folder\InsightOs-acceptance\backend\app\agent\providers.py:233).
Each async `__anext__()` call is bounded by the remaining time.
Expired deadlines raise `provider_timeout`.

This is isolated reader behavior and is not yet wired to the model router or a
production stream route.

## Bounded buffering

The parser enforces:

- 512 KB default network chunk limit
- 1 MB default input/output limit
- Maximum NDJSON line size
- Separate content and hidden-thinking byte accounting
- Aggregate output accounting

Invalid, oversized, or non-JSON chunks raise public provider errors.

## Source closure and cancellation

`OllamaStreamAsyncReader` closes the async source in `finally` on:

- Successful exhaustion
- Parser errors
- Oversized input or output
- Timeout
- Task cancellation
- Missing completion marker
- Early consumer close

The reader also calls `parser.cancel()` for task cancellation and early consumer
`GeneratorExit`.

This audit added:

- `Parser.cancelled` visibility
- `GeneratorExit` handling
- `resolve_streaming_provider()`
- A test for early consumer close
- A test for opt-in resolver behavior

## Production Ollama stream state

The acceptance provider contains no `stream=true` in application code.
It has `stream=False` in:

- The Ollama unload request
- The Ollama buffered chat request

Training/evaluation code does contain separate `stream=True` paths, but those
files are unrelated to the application chat provider and were not activated or
executed.

## Live stream endpoints and raw chunks

No stream endpoint is registered in `backend/app/agent/api.py`.
No `StreamingResponse` is used for assistant chat.
No raw Ollama chunk reaches frontend code.

The existing frontend chat submission still calls `sendConversationMessage()`
and receives the buffered JSON response.

## Progress, validation and text delta distinction

Public progress events may describe only established stages:

- Request accepted
- Waiting for inference
- Model execution started
- Tool execution started/completed
- Validation started/completed

The backend event emitter rejects `text_delta`.

Final response delivery remains a separate terminal `completed` event after:

- Response validation
- Evidence validation
- Successful database transaction
- Workflow state commit

A future incremental display of validated plain-text responses would require a
separate, explicitly approved policy. It must not apply to analytical,
tool-driven or evidence-dependent responses until their existing validation
has succeeded.

## Test-to-claim mapping

| Claim | Test |
|---|---|
| Fragmented and complete NDJSON | `test_fragmented_async_source_and_completion` |
| Request timeout | `test_async_timeout_and_malformed_completion` |
| Missing completion marker | `test_async_timeout_and_malformed_completion` |
| Task cancellation cleanup | `test_async_cancellation_closes_source` |
| Early consumer close cleanup | `test_early_consumer_close_cancels_parser_and_closes_source` |
| Close error preserves provider error | `test_close_error_does_not_mask_provider_error` |
| Final chunk and completion | Stage B parser foundation tests |
| Oversized chunk/output | Stage B parser foundation tests |
| Malformed provider JSON | Stage B parser foundation tests |
| Provider failure | `test_provider_validation_and_persistence_failures_emit_no_completed_event` |
| Persistence failure | `test_provider_validation_and_persistence_failures_emit_no_completed_event` |
| Completion after persistence | `test_successful_lifecycle_emits_progress_then_completed_after_commit` |
| Foreign conversation and lease conflict | `test_authentication_foreign_conversation_and_lease_conflict_are_public_events` |
| Duplicate and superseded terminal events | `test_supersession_cancellation_and_duplicate_terminal_are_distinguished` |
| Opt-in provider resolution | `test_streaming_resolver_is_opt_in_and_rejects_unsupported_capability` |
| Text delta not rendered | `frontend/src/assistantStream.test.js` |

## Cleanup findings

The reader now handles normal completion, timeout, provider/parser error,
task cancellation, and early consumer close. The source is closed in `finally`.
The parser is canceled on task cancellation and early consumer close.

Source `aclose()` failures are now isolated: they do not replace the generation,
timeout, parser, provider, or cancellation outcome. A focused test verifies
that a close error does not mask `provider_inference_failed`.

## Remaining limitations

- No concrete Ollama async HTTP transport.
- No `OllamaProvider.stream_complete()`.
- No production stream route.
- No model-router streaming integration.
- No live provider cancellation test.
- No live persistence-disconnect test.
- No live TTFT measurement.
- No live response chunk exposure.
- No actual public progress event producer is wired to chat execution.

## Recommendation

**Require one report clarification, but C1 implementation is otherwise acceptable
as a design and mocked foundation.**

The Stage C1 completion report must be corrected to distinguish:

- Isolated async/provider abstractions
- Mocked integration tests
- No production stream activation
- No concrete Ollama streaming request

The implementation should not be described as end-to-end streaming or a concrete
Ollama streaming integration.
