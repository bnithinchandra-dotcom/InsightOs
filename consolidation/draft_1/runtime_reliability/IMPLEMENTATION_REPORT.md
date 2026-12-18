# Runtime Reliability Implementation Report

## Implemented

- Added request-graph invocation timing telemetry to durable workflow scope and chat response metadata.
- Added explicit unsafe-engine reconciliation using existing task states:
  - A running non-idempotent deterministic engine reservation is changed to `blocked`.
  - `error_code=outcome_uncertain` records that completion is indeterminate.
  - Recovery repeats remain blocked; automatic replay is prohibited.
- Added missing-assistant replay recovery: a same-ID retry now re-enters the original workflow instead of replaying a stale or missing assistant sequence.
- Preserved existing PostgreSQL advisory locks, ownership checks, fingerprints, interrupt handling and LangGraph checkpoints.

## Modified files

- `backend/app/agent/request_admission.py`
- `backend/app/agent/request_workflow.py`
- `backend/app/workflow_execution.py`
- `backend/tests/test_request_admission_postgres.py`

## Not changed

- Four model assignments.
- Training data, model files or training manifests.
- LangGraph as the orchestration framework.
- PostgreSQL as the supported durable store.
- Existing public tool registry or engine scheduler.
