# InsightOS C2.1 final correction implementation

## Implemented

### F1 — Conversation history classification

- Added durable `Conversation.history_class` with `normal`, `stream_test`, and
  `legacy_unverified`.
- Kept `is_stream_test` compatibility in existing routes.
- Added migration `c21c0f1e2a73` to backfill historical classifications conservatively.
- Explicit stream evidence becomes `stream_test`.
- Explicit ordinary workflow evidence becomes `normal`.
- Remaining legacy conversations become `legacy_unverified`.
- `_bounded_history` returns no provider history for stream-test or legacy-unverified
  conversations.
- Marked assistant replies and their preceding user prompt are excluded when found in
  a mixed historical message list.

### F2 — Dispatch and usage accounting

- Added explicit workflow fields for receipt, dispatch state, settlement status,
  and finalization state.
- Confirmed no-dispatch provider codes settle as zero dispatch.
- Partial provider usage remains attached to typed provider errors.
- Strict usage fields remain measured only when integer, non-negative and valid.
- Settlement remains idempotent per workflow/receipt identity.
- Unknown transport outcomes remain estimated unless reliable no-dispatch evidence exists.

### F3 — Durable workflow finalization

- Finalization intent fields are committed on workflow state.
- Repeated cancellation remains shielded until owned settlement/finalization workers
  finish.
- Persisted assistant/workflow/token clearing remain in one success transaction.
- Recovery reconciles stream receipt and finalizes stale workflow state only with
  workflow/conversation ownership checks.
- Processing tokens are cleared only when still owned by the admitted workflow.

## Changed source files

- `backend/app/models/conversation.py`
- `backend/app/models/workflow.py`
- `backend/app/agent/runtime.py`
- `backend/app/agent/api.py`
- `backend/app/agent/account_budget.py`
- `backend/app/migrations/versions/c21c0f1e2a73_add_conversation_history_classification.py`

## Changed tests

- `backend/tests/test_agent_history_classification_migration.py`
- Existing streaming, runtime, migration, lifecycle and account suites were extended
  or used for final verification.

## Normal chat compatibility

Normal chat remains on the buffered provider path. Normal conversations continue to
build ordinary provider history. Stream-test and legacy-unverified conversations
never enter ordinary context.
