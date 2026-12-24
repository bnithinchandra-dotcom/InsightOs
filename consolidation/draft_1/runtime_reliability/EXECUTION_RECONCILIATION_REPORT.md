# Execution Reconciliation Report

## Status

`IMPLEMENTED — NOT VERIFIED`

## Implementation

The durable request controller now detects running non-idempotent deterministic engine reservations before dispatch/replay.

When an uncertain reservation is found:

- The task becomes `blocked`.
- `error_code` becomes `outcome_uncertain`.
- The controller raises `execution_reconciliation_required`.
- The workflow is finalized as blocked rather than successful or failed.
- Repeated recovery does not dispatch the engine again.

## PostgreSQL evidence

- Disposable PostgreSQL 16 database migrated successfully.
- `test_uncertain_engine_reservation_is_not_reexecuted` passed against real PostgreSQL.
- Earlier broad PostgreSQL run produced 50 passes and exposed two implementation defects.
- One defect was fixed and passed in isolation.
- Missing-assistant retry remained under investigation because the focused process did not terminate in this environment.
