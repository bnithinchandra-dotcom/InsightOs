# Durable recovery — design and verification boundaries

Implemented and verified at real controlled execution boundaries. Direct analytics
workflow `d4c4100bac3486970136569b33e95c25` reused engine task
`f807c643abd245b2a1ec96bca71364a0` across application restart; clarification
workflow `d03e7af55b827732cd25085673ebdd60` also resumed and completed under its
original identity. Approval, rejection and approved-execution recovery passed.
See the evidence report for exact receipts, failures and timings.

The implementation uses the existing pooled PostgreSQL saver and the same
PostgreSQL database as workflow/task/conversation persistence. No SQLite saver,
checkpoint-disable flag or alternate checkpoint database was added.

## Ownership and invocation

Normal PostgreSQL chat admission first obtains a dedicated connection-level
PostgreSQL advisory lock for the owner/conversation. Another process receives 409
instead of entering the graph. The dedicated connection holds this lock across
the invocation; process death releases it without waiting for a stale lease.
Authorization is checked again using current database records before graph stages
and restored-state use. A client cannot select a foreign thread through resume.

The request ID's owner/conversation-scoped workflow identity and a persisted
submission ledger bind every initial message/continuation to its payload hash.
Same ID/same payload returns the existing message IDs. Different payload is 409.
Running/unfinalized admission is not silently treated as a new request. The UI
retains retry identity across page refresh in session storage.

Continuation payloads are committed with the admitted answer or approval before
invoking `Command`. Recovery can therefore bridge a crash between HTTP admission
and graph resumption. Already-consumed clarification message IDs are not applied
to a later clarification interrupt. Original objective and original workflow ID
are preserved; clarification answers do not create linked replacement workflows.

## Execution reconciliation

Stable engine task identity is established by the existing scheduler before the
engine callback. It binds operation, arguments and current source fingerprint.
Completed records are reused on reentry with the same key. Existing specialist
handoff identities and dependencies are retained.

If a non-idempotent engine reservation is still `running`, central recovery fails
closed with `execution_reconciliation_required`; it neither resets the record nor
blindly invokes the operation. The underlying engine may have completed before
its scheduler receipt was committed, so that ambiguity requires operation-specific
reconciliation. A reservation is not proof of execution. Fixture PostgreSQL tests
verify that no scheduler callback is dispatched in this case.

A pristine admitted request with no checkpoint and no task reservation can be
reconstructed from its immutable owned message. If task records exist but the
request checkpoint is missing, automatic execution is refused. Completed graph
state wins over a stale workflow status flag; recovery of a terminal graph only
replays/finalizes its persisted response reference.

Final assistant persistence is transactional with submission response identity.
An execution-boundary progress response is updated in place after recovery, so
the original request retains one assistant message rather than adding a second
final answer. Clarification/approval exchanges have their own admitted message
IDs within the same workflow.

## Real acceptance method

The recovery probe uses an already ingested and normalized CSV fixture, existing
installed Ollama models, real engine execution and actual HTTP authentication.
`INSIGHTOS_REQUEST_TEST_PAUSE_AFTER_EXECUTION=1` is allowed only with
`INSIGHTOS_ENV=verification`; it adds a static graph boundary after dispatch.
It also pauses after confirmed cleaning execution, before final response
validation, to verify reuse of the registered cleaned file on recovery.
After a completed engine task and authoritative result are saved, the probe
restarts only the disposable backend, resumes the original thread, and compares
execution/message identities. It does not edit graph checkpoints or application
records to manufacture a waiting state.

The test pause is not a production user flow. It establishes a controlled
post-execution/pre-final-response recovery boundary, not proof that arbitrary
mid-engine termination can be automatically replayed. Uncertain completion is
explicitly blocked as described above. Real run IDs/results and fixture coverage
are in `END_TO_END_RECOVERY_EVIDENCE.md`.

## Limits

SQLite development callbacks remain non-durable compatibility behavior. Durable
acceptance requires PostgreSQL and successful saver initialization. The change
does not add streaming, new cancellation UI, browser acceptance, full Compose
acceptance, packaging, clean-laptop installation or backup/restore evidence.
Historical callback-based workflows continue to use their existing recovery
handler; only workflows marked `request_graph_version=1` use central recovery.
