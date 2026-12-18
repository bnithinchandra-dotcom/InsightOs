# InsightOS C2.1 final correction security review

## Security result

The implementation preserves local-only operation and existing authentication,
authorization, account limits and conversation ownership.

### F1

Ordinary context is limited to `history_class == "normal"`. Stream-test and
legacy-unverified conversations fail closed.

### F2

No-confirmed-dispatch outcomes settle zero usage. Valid partial usage is not
fabricated and unknown dispatch remains explicitly estimated or pending.

### F3

Finalization is tied to workflow/receipt ownership and processing-token ownership.
Repeated cancellation cannot be used to clear another request's token.

## Local-first compatibility

- No cloud database or object-storage adapter.
- No internet-dependent functionality.
- PostgreSQL, Redis, MinIO and Ollama remain local-service components.
- No model role or lifecycle residency change.
- Normal chat remains buffered.

## Remaining unverified security boundaries

- PostgreSQL lock ordering under real contention.
- Cross-process finalization and receipt recovery.
- Real Ollama unload/runner stop confirmation.
- Live proxy disconnect and ASGI cancellation behavior.
