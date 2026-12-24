# HTTP disconnect reconciliation — 2026-12-18

## Execution boundary and correction

The durable FastAPI route previously used a synchronous `def` handler. FastAPI ran the whole LangGraph invocation in a worker thread; closing the HTTP socket did not stop that thread. The previous live workflow `9d21f409af1151f2cb4c90a6dbb1a8bb` completed after disconnect. Cancelling an async request cannot terminate a synchronous provider or engine operation safely.

The PostgreSQL route now watches the ASGI `receive()` stream for `http.disconnect` while the synchronous invocation remains owned by `anyio.to_thread.run_sync`. On disconnect it sets an in-process event and persists `client_disconnect` in `workflow_executions.source_scope`. Each graph stage checks that event and persisted marker before and after work. An in-flight stage may finish and persist its actual task result; no later graph stage starts. `_finish` reconciles to `cancelled/client_disconnected` unless the durable shared deadline has expired. The marker distinguishes `cancellation_requested`, `operation_reconciled`, and whether an operation `completed_after_disconnect` or was `interrupted_before_completion`. The original deadline is retained. A completed request ID still replays its existing assistant and task identity.

The first implementation polled `Request.is_disconnected()` and missed a real socket reset: workflow `95cf2de145aa07e896fc4c8519b37623` completed with no marker. Switching to the ASGI receive loop produced the observed correction. This failed probe is retained as evidence.

## Live socket and PostgreSQL evidence

- A complete authenticated HTTP POST was sent over a raw socket and reset after one second. Workflow `52c23fff9962269a59fb9384093332a7` became `cancelled/client_disconnected`. PostgreSQL recorded `operation_reconciled`; the provider's final artifact and a failure artifact were retained, with one assistant message. Replay returned HTTP 200 and the same workflow ID.
- Workflow `ee1f1c3261d03906edd4d1bf9274f9ff` was reset during provider work, then the backend alone was restarted. Authenticated replay returned the same ID. PostgreSQL retained deadline `2026-12-18T14:19:49.481692+00:00`, `cancelled/client_disconnected`, `operation_outcome=completed_after_disconnect`, two artifacts, and one assistant. This means the operation completed after transport loss; it does not claim the provider was preempted.
- An immediate socket reset before admission produced no workflow row for `23ab994595930d26559900e3b8fd0c12`; the probe was stopped after confirming no admission. No cancellation of a nonexistent workflow is claimed.
- For a controlled expiry test only, cancelled workflow `3dc370aeccfdbd94543e3a0c4e3dd52c` had its disposable JSON deadline shortened from `2026-12-18T14:34:23.870524+00:00` to `2026-12-18 14:15:02.731743+00`. After backend restart, replay returned the same ID and authenticated recovery persisted `failed/workflow_deadline_exceeded`, the shortened deadline unchanged, two tasks, zero engine tasks, and one assistant.

Focused graph test `test_disconnect_before_clarification_resume_stops_new_provider_stage` passed. Real PostgreSQL admission tests: 7 passed. A running synchronous engine operation and the narrow final-persistence race were not captured live; no claim of safe engine preemption or complete cancellation acceptance is made. The existing non-idempotent engine reconciliation gate remains the authority for uncertain outcomes. A dedicated controlled engine-boundary test remains necessary.
