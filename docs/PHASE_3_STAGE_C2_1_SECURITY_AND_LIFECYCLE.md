# InsightOS Phase 3 Stage C2.1 security and lifecycle

## Round 2 security and lifecycle corrections

- Legacy stream-test workflow scope is included in migration quarantine.
- Ordinary provider history excludes a marked legacy assistant reply and its preceding
  user turn.
- Confirmed no-dispatch status is settled with zero accounting.
- Malformed provider records preserve validated usage telemetry without estimating
  more than the documented allowance.
- Resident-model census entries are fail-closed.
- Disconnect cleanup owns settlement and workflow finalization workers.

## Current security and lifecycle after the independent audit

- Conversation mode comes from the database. Both routes require authentication and applicable scope checks. The normal history and workflow readers exclude test conversations. Isolated recovery locks the conversation before its workflow and clears only the matching token. It can cancel a stale workflow without replaying it.
- A PostgreSQL stream transaction sets a 5-second row-lock timeout and 15-second per-statement timeout. Blocking SQL is sent to a worker that the request drains on cancellation. The dedicated account reservation commits before the provider runs. Usage reconciliation can complete after a disconnect or a failed assistant write.
- A connected cancellation before commit produces one metadata-only cancelled terminal when the response is writable. If commit is already authoritative it produces completed when writable. An observed disconnect suppresses terminal delivery. Every ASGI send has a 15-second deadline. A timed-out or failed send ends delivery and triggers cleanup.
- Buffered and isolated Ollama paths share an in-process lifecycle manager for the configured endpoint. Interrupted inference requires an unload acknowledgement and a fresh residency check. A failed release leaves explicit uncertainty. The next request can attempt a bounded control-plane recovery and fails closed while release remains unverified.
- Queue timeout covers slot acquisition. Provider I/O and cleanup, per-send deadlines, connection acquisition and per-statement waits are separate. A successful database commit cannot be cancelled retroactively. Crash recovery, transport failure and proxy buffering can prevent a terminal from reaching the client. Multi-process Ollama serialization and live unload guarantees require separate evidence.

The sections below describe earlier revisions of C2.1. [Audit correction report](PHASE_3_STAGE_C2_1_AUDIT_CORRECTIONS.md)


## Authentication

The test route uses `AuthenticatedUser`, so it follows the existing cookie-authenticated
session dependency. Mutating requests require `X-InsightOS-Request: 1`, and the existing
account header must match the authenticated account.

No weaker authentication path or bearer bypass was introduced.

## Conversation authorization

Before the stream setup transaction:

- The conversation must belong to the authenticated owner.
- Project access is checked when a project is set.
- Dataset access is checked when a dataset is set.
- Foreign or inaccessible conversation IDs return a public 404.

## Processing lease

The route mirrors the normal chat route:

- A running processing token is stored.
- A recent `Processing` state returns HTTP 409.
- Success, failure and disconnect clear the token only when it matches the request.
- Superseding requests prevent completion of the older workflow.

## Generation serialization

The route checks the same `AgentModelRouter._generation_lock` using
`acquire(blocking=False)`. It sleeps asynchronously for at most 20 ms between
checks and uses a monotonic deadline derived from the configured timeout. There
is no acquisition worker to outlive a disconnected request. After a successful
attempt, the coroutine records ownership before its next suspension point and
releases once in its finalizer. A timed-out or cancelled waiter leaves the owning
request's semaphore slot alone.

## Account budgets

The route enters `account_generation(owner.id)`. Provider usage is recorded when usage
metadata is available. If Ollama does not provide output usage, the configured output
reservation is used as existing account-budget behavior defines.

No account-budget bypass was introduced.

## Model lifecycle

The route uses `process_model_lifecycle()` and `async_generation_lease()`.

The Ollama request sets `keep_alive: 0`. The provider reader and HTTP transport
close before the lifecycle lease exits. Threaded entry and exit are awaited
through cancellation. If cancellation races a successful entry, lease exit
still runs, and the process-wide slot remains held until exit finishes.

## Public event safety

Safe event payloads contain stage/status/code/message/timing fields only.

The route does not emit:

- `text_delta`
- Hidden thinking
- Raw provider JSON
- Internal prompts
- Tool arguments or results
- Analytical drafts
- Private data
- Stack traces

## Completion ordering

The metadata-only `progress/output_checks_passed` event confirms that the
provider sent a completion marker and the reply is non-empty and within the
UTF-8 persistence limit. The isolated route does not run the ordinary
assistant's response or evidence validation. A successful transaction commits
the assistant message and workflow state before emitting `completed`.

If persistence fails, an `error` terminal event is emitted and no `completed` event
is emitted.

## Cancellation

The route distinguishes:

- Client disconnect
- Explicit or superseding request cancellation
- Provider timeout
- Provider error
- Parser error
- Missing, blank, or oversized provider output
- Persistence failure

The response listens for ASGI disconnect during provider waits and closes a
generator suspended at a send. A disconnected transport may deliver zero
terminal events. The route records cancellation for a still-running workflow,
without rewriting a workflow whose completion has already committed. No live
Ollama or real network disconnect was tested, so remote stop timing remains
unverified.

## Cleanup

Success, provider error, timeout, cancellation, and supersession paths attempt to:

- Clear or preserve the correct processing lease
- Finish or cancel the workflow consistently
- Release the generation lock
- Exit the account context
- Exit the model lifecycle lease
- Close the async HTTP response/source

Cleanup preserves a newer request's processing token. Database terminal writes
remain best effort if the database is unavailable during cleanup.

## Additional cancellation and transport checks

The NDJSON parser never treats a network chunk boundary as a line boundary.
Each data record is subject to UTF-8 and size checks. A completion marker must
be followed only by empty lines or EOF. Length-truncated replies are treated as
failed isolated generations. Provider exception messages and raw error bodies
remain internal. Public event fields accept only scalar metadata, and malformed
events cannot advance the sequence.

Cancellation observed before the assistant transaction commits aborts that
transaction and leaves the original user message in place. The route checks for
pending cancellation after executing the SQL flush and immediately before commit
without yielding while holding the row lock. Synchronous database operations
are not preemptible. A disconnect during or after commit can leave a successful
persisted reply and zero delivered terminal events. The response finalizer
does not overwrite committed completion. Transient cleanup failure is retried
on close while preserving the original pending terminal outcome.

Mocked HTTP and in-process ASGI tests exercise real parser, transport-close,
and route paths. They do not establish remote Ollama cancellation timing under
an actual network interruption. That belongs to a separately approved integration
stage alongside live stream recovery and validation before any UI rollout.
