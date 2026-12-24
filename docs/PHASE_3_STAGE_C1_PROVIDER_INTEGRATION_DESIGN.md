# Phase 3 Stage C1 provider integration design

## Scope

Stage C1 prepares provider integration only. It does not activate a stream route,
replace the buffered chat endpoint, enable `text_delta`, or perform live Ollama
inference.

## Existing provider architecture

`ModelProvider` requires `complete()` and `check_health()`. Ollama currently implements
the complete operation with `"stream": false` and `keep_alive: 0`. The Ollama
`OllamaStreamChunkParser` is isolated from that method.

The model router owns:

- Role-to-model selection
- Request deadlines
- Process-wide inference serialization
- Retry behavior
- Account token accounting
- Model lifecycle leases
- Request telemetry

## Backward-compatible future interface

`StreamingModelProvider` defines an opt-in async interface:

```text
stream_complete(request) -> async iterator[OllamaStreamChunk]
```

This does not modify `ModelProvider.complete()`. An Ollama streaming implementation
would be required to support both interfaces if compatibility is retained.

`OllamaStreamChunk` contains provider content and completion metadata. It must remain
inside the provider/runtime boundary. Hidden-thinking and tool fields must not become
public stream events.

`OllamaStreamAsyncReader` is an isolated, bounded adapter for mocked async sources.
It:

- Uses one request deadline
- Parses each fragment through `OllamaStreamChunkParser`
- Cancels parser state on async cancellation
- Requires a final completion marker
- Closes its async source in `finally`

## Provider lifecycle

A future implementation should:

1. Validate capabilities and request size.
2. Acquire the existing generation lock and account budget.
3. Acquire the model lifecycle lease.
4. Open an async Ollama HTTP connection.
5. Read bounded NDJSON chunks.
6. Parse provider JSON safely.
7. Convert provider chunks only into internal chunks or public progress events.
8. Stop on cancellation or request deadline.
9. Preserve usage telemetry.
10. Complete validation in the existing runtime.
11. Release lifecycle and account resources.
12. Persist before emitting `completed`.

## Timeout and error behavior

The future stream must use the remaining request deadline, not a separate unbounded
timeout. Malformed JSON, missing completion, provider error, oversized chunks, and
oversized output remain provider errors. HTTP transport timeout and disconnect errors
must be distinguished from ambiguous inference timeout. Existing retry policy remains
authoritative and must not retry ambiguous generation.

## Resource cleanup

The async reader must close the HTTP response and underlying async iterator on normal
completion, timeout, provider error, cancellation, and disconnect. Model release remains
the responsibility of `ModelLifecycleManager`; the stream adapter must not unload a lease
that the generation operation still owns.

