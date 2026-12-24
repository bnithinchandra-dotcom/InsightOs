# InsightOS C2.1 final correction design

## Scope

This design addresses F1 legacy history, F2 provider/usage accounting, and F3
cancellation-safe durable finalization for the local-first InsightOS application.

No cloud adapter, live database migration, live Ollama request, service restart,
model change, or default chat behavior change is part of this design.

## Current architecture

- FastAPI owns local conversation admission and streaming-test routes.
- PostgreSQL stores conversations, workflows, messages, users and receipts.
- Redis remains a future coordination resource; the current model semaphore is process-local.
- Ollama is accessed through `OllamaProvider`.
- Normal chat remains on buffered `stream=false`.
- The streaming-test route is opt-in and uses `stream=true`.
- `keep_alive=0` and sequential model generation remain unchanged.

## F1 root cause

The existing boolean `is_stream_test` only marks positively identified test
conversations. It has no durable fail-open/fail-closed state for legacy history.
Runtime history construction accepts message rows by conversation ID and does not
enforce a conversation classification at the provider boundary.

## F2 root cause

The streaming route reserves an estimated allowance before provider iteration.
Settlement currently lives inside workflow JSON and is based on local variables.
It may miss process-crash or repeated-cancellation recovery. Provider errors also
need separate dispatch and measurement states.

## F3 root cause

Response cleanup owns workflow finalization indirectly. A second direct cancellation
can interrupt the response task before the settlement/finalization transaction
finishes. The workflow and conversation records need a separate durable intent.

## Proposed data model

Extend `Conversation` with `history_class`:

- `normal`
- `stream_test`
- `legacy_unverified`

Keep `is_stream_test` for compatibility, but make `history_class` the authoritative
provider-history policy. Existing positively identified test conversations become
`stream_test`; positively identified normal conversations become `normal`; unknown
legacy conversations become `legacy_unverified`.

Extend `WorkflowExecution` with minimal durable finalization fields:

- `stream_usage_receipt_id`
- `stream_dispatch_state`
- `stream_settlement_status`
- `stream_finalization_status`
- `stream_finalization_attempt_count`
- `stream_finalization_last_error`
- `stream_finalization_completed_at`

Usage receipt identity and counts remain in workflow/source-scoped durable JSON
until a dedicated receipt table is justified. The local user row retains the account
reservation fields and cooldown.

## State transitions

Dispatch:

```text
reserved -> dispatching -> rejected_before_dispatch | dispatched | dispatch_unknown
dispatched -> completed | partial | interrupted
```

Settlement:

```text
pending -> measured | estimated | zero_dispatch | pending_reconciliation
pending_reconciliation -> settled
```

Finalization:

```text
pending -> processing -> completed | retryable_failure | permanently_failed
```

## Lock and transaction ordering

Preserve existing ownership order:

1. Account/user
2. Workflow
3. Conversation

Provider generation occurs outside database transactions. Persistence acquires
conversation before workflow consistently. A finalizer must settle account/workflow
before marking final completion and clearing the owned processing token.

## Recovery

Recovery discovers running workflows with pending/retryable stream finalization.
It reuses the workflow/receipt idempotency key, reconciles settlement, verifies the
conversation token, finalizes workflow state, and clears only that owned token.

## Compatibility

- Existing normal chat remains buffered.
- Model roles and `keep_alive=0` remain unchanged.
- PostgreSQL and SQLite scratch tests remain supported.
- No cloud storage or authentication is introduced.

