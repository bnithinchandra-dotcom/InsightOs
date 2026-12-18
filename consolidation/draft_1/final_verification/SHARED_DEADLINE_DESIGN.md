# Shared request workflow deadline

## Ownership and hierarchy

The durable request graph owns a single 1200 second wall clock deadline. Admission obtains PostgreSQL `clock_timestamp()` and stores an ISO 8601 UTC `workflow_deadline_utc` in the workflow's `source_scope` JSON. Continuation and recovery read the same value. Legacy request checkpoints without this field derive it once from the original `started_at`, rather than receiving a new full allowance. The database clock is used to compare persisted deadlines across processes and hosts; within an invocation, `time.monotonic()` tracks the remaining interval so local clock changes cannot enlarge it.

The 1200 second analytical model limit is an upper bound within this request allowance. Planning, everyday chat, and other provider calls retain their narrower category limits. `AgentModelRouter.complete` takes the minimum of its category/configured timeout and the remaining request allowance before queue admission and provider dispatch. The provider uses that bounded request timeout for its HTTP request and stream iteration. The request graph checks remaining time before and after each node. A synchronous deterministic engine cannot be forcibly stopped safely; its result is checked when it returns, and a late result cannot turn the request successful. Task records and existing reconciliation remain the authority for whether its side effect occurred.

The 600 second workflow task limit bounds an individual deterministic task, rather than the entire analytical provider call. The browser's 600 second maximum bounds a separate local browser worker and terminates it on timeout. Neither cap was raised. HTTP proxy/request limits remain 1200/1260 seconds, and diagnostic/lifecycle bounds remain short as documented in `TIMEOUT_CORRECTION_REPORT.md`.

## Resume and finalization

Clarification and approval interrupts persist a checkpoint while the original UTC deadline continues to elapse. A resumed or recovered invocation recomputes the budget from the stored deadline. If expired, `_invoke` bypasses graph execution and `_finish` persists a failed deadline outcome. Before final response persistence `_finish` checks the database clock; it also checks again after flushing a proposed success and replaces that success with a failed response if the deadline elapsed. A provider or graph stage finishing late receives `workflow_deadline_exceeded`. No new operation starts with an exhausted invocation budget.

## Limits and reconciliation

- A running synchronous engine is not preempted. Existing durable task status and `reconcile_execution` govern replay. A late request result is failed; an engine that completed before the post check remains recorded and must not be executed twice.
- A client disconnect does not currently cancel synchronous request graph execution. Provider HTTP timeouts bound duration, but immediate disconnect cancellation needs an asynchronous ownership design and live verification.
- The durable PostgreSQL path was tested with deterministic doubles, not a live PostgreSQL restart or model stream. The final database clock check narrows late commit races; a strict distributed real time guarantee across the gap between last clock read and transaction commit would require database side enforcement.
- Other legacy API routes and standalone browser execution do not inherit this request graph's deadline. Their existing operational limits remain in effect.
