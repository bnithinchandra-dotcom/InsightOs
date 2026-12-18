# PostgreSQL restart and recovery evidence

The live verification database is `insightos_live_verify_20261218` on the pre-existing isolated PostgreSQL container. Its migration revision is `f44a1b2c3d4e`; workflow tables and `checkpoints`, `checkpoint_blobs`, `checkpoint_writes`, and `checkpoint_migrations` exist. `ck_workflow_tasks_timeout_bounds` enforces `timeout_seconds` from 1 through 600. The shared workflow deadline is stored in `workflow_executions.source_scope` JSON as `workflow_deadline_utc`; there is no separate deadline column.

## Completed request, backend restart, recovery and replay

An actual authenticated Everyday Chat request reached local Ollama and completed under workflow `c0e0102c9f12ca942d3d7768cd35f6b1`. Its persisted deadline was `2026-12-18T09:37:02.949857+00:00`. The verification backend process was stopped and restarted without changing PostgreSQL. `POST /api/v1/chat/workflows/{id}/recover` returned HTTP 200 with the same workflow ID. Replaying the original request ID returned HTTP 200 with the same workflow ID. After restart, the deadline string was unchanged, status remained `completed`, assistant count was 1, and task count was 1. This proves replay identity and no duplicate assistant/task for this completed Everyday Chat request; it does not prove deterministic engine replay.

PostgreSQL timestamps (UTC): started `2026-12-18 09:17:02.973726`, completed `2026-12-18 09:17:11.052177`. Persisted task key `request:response:0:final`, task ID `4fbef21187f74c2dacc71cde56258156`.

## Clarification checkpoint restart

Actual 8B orchestration produced a clarification interrupt in workflow `6274139b8daa325e68866f9cc5df0b2d` after 34.33 seconds. PostgreSQL showed `blocked`, `waiting_for=clarification`, deadline `2026-12-18T09:38:02.953516+00:00`. After backend restart, a clarification continuation returned HTTP 200 in 140.79 seconds with the same persisted deadline. The final workflow was `failed`, error `request_stage_invalid`, because the real 8B planning output proposed both a tool and specialist handoff and remained invalid after the allowed repair. The failure is preserved; a successful clarification completion is not verified.

## Controlled expired recovery

Actual 8B orchestration created clarification checkpoint `8af567364d489b2baf18daf217da1aa4`, initially `blocked` with one task. Only this disposable database record's JSON deadline was changed to one second before PostgreSQL `clock_timestamp()`; this is a controlled expiry, not a naturally elapsed 20 minute request. After backend restart, authenticated recovery returned HTTP 200 with persisted status `failed`, error `workflow_deadline_exceeded`, no waiting state, the forced deadline unchanged, task count still 1, and one assistant message. No graph or model work was duplicated during recovery. The original unmodified deadline was `2026-12-18T09:44:12.308884+00:00`.

PostgreSQL timestamps (UTC): started `2026-12-18 09:24:12.462211`, completed `2026-12-18 09:24:40.242253`. The checkpoint's persisted task key was `request:plan:0`, task ID `3353fa0369bd4458a3e900b2b4f7fa81`; it remained the only task after recovery.

## Limits

These are live PostgreSQL and HTTP tests. The completed replay used the real 1.7B provider; the expired checkpoint used real 8B planning. An approval checkpoint, deterministic engine replay, and recovery during an uncertain engine execution were not produced in this environment. The isolated database had no approved ready dataset, and the real 8B clarification continuation failed its planning contract.
