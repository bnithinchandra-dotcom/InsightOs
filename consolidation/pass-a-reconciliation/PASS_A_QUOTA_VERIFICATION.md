# Pass A — Quota Policy Verification

## Summary

| Policy | Backend implementation evidence | Finding |
|---|---|---|
| 24,000 tokens per account; 5-hour cooldown; fresh allowance after expiry | `backend/app/agent/account_budget.py`; `backend/tests/test_account_model_budget.py` | **Verified in code and test source.** The focused test covers denial at 4h59m, admission after the additional minute, and a fresh usage total. |
| Five successfully generated/saved dashboards; 3-hour rolling/cooldown window | `backend/app/agent/dashboard_quota.py`; `backend/tests/test_dashboard_quota.py`; dashboard API save path | **Verified in code and test source.** Only successful settlement increments usage; the fifth success sets a three-hour cooldown. Failed/cancelled runs release their reservation. |
| Frontend/backend message and response contract | Backend quota response and `frontend/src/Dashboards.jsx` | **Contradicted by code.** Enforcement is three hours, but backend denial copy says “this week”; frontend reads a `window_days` field absent from the actual response. |

“Verified in code and test source” does not mean this Pass A reran the suite.
The prior Stage 2 final audit recorded a passing current backend test run;
older quota reports conflict and are stale. No production service or database
was accessed here.

## Account token budget

`account_budget.py` defines `ACCOUNT_MODEL_TOKEN_LIMIT = 24_000` and
`ACCOUNT_MODEL_COOLDOWN = timedelta(hours=5)`. The ordinary generation
context records usage and caps the stored count at 24,000. Reaching the cap
sets the cooldown deadline. Calls during an unexpired cooldown are rejected;
after expiry, usage and cooldown are reset before admitting a new call.

Streaming has a separate persisted reservation/settlement path. It locks the
user/workflow row where supported by the database, conservatively reserves an
estimated input-plus-output allowance before dispatch, and settles measured
usage at most once per workflow. A known no-dispatch outcome charges zero;
missing usage is treated conservatively. An expired stream debit remains
charged to avoid a late reconciler refunding against a newer reservation.
These safeguards are distinct from the dashboard quota.

The focused test source covers account isolation, missing usage, rejection at
4h59m, and fresh allowance after five hours. The prior final Stage 2 backend
suite included the focused account-budget tests. The test source does not prove
production database locking behavior or provider usage-meter accuracy.

## Dashboard generation quota and concurrency

`dashboard_quota.py` defines a limit of five, a rolling window equal to three
hours, and a one-hour in-flight reservation expiry. The generation record is
per user and has `reserved`/`succeeded` states:

- reservation is created before generation;
- a second active reservation for that account is denied;
- failure/cancellation deletes the reservation and does not count;
- successful completion is recorded with `completed_at`;
- the fifth success sets the user cooldown to the success time plus three
  hours;
- expired reservations and out-of-window successes are removed from active
  accounting.

The account row is selected `FOR UPDATE`, and the focused test source exercises
two simultaneous reservations using file-backed SQLite. Row-level locking is
database-dependent; the SQLite concurrency test is not a substitute for
PostgreSQL locking/transaction tests. Existing audit results include skipped
PostgreSQL/MinIO integration tests.

The focused test source verifies five successes, sixth denial, failed-run
release, account isolation, one active concurrent reservation, persistence
across a new session factory, rolling expiry, dashboard deletion not restoring
quota, and expired-reservation cleanup. It does **not** explicitly test the
exact three-hour boundary; the 7-day rolling-window test is not a boundary
test.

## Exact API/UI mismatch

Backend quota payload fields are `limit`, `cooldown_hours`, `used`,
`reserved`, `remaining`, and `next_reset_at`. It does not return
`window_days`.

The backend denial message in `backend/app/agent/dashboard_quota.py` says:

> You’ve used this week’s dashboard generations. You can generate another after the next reset.

The dashboard status UI in `frontend/src/Dashboards.jsx` formats
`quota.window_days`. Its test fixture supplies `window_days: 7` and expects a
seven-day message, so that mock can conceal the response-contract mismatch.
The actual configured backend denial window is three hours, not one week.

Required resolution when implementation is authorized: align message and
status presentation with the API's actual three-hour `cooldown_hours` and
`next_reset_at` contract (or intentionally add a documented field and enforce
the same policy). Test the real response shape, missing/reset timestamps,
cooldown boundary, and frontend display without hard-coded contradictory mock
values.

## Suggested verification before Stage 2 passes

1. Run focused token/dashboard suites and the full backend suite in the
   dependency-ready target after migration reconciliation.
2. Add exact boundary tests at 4h59m/5h and 2h59m/3h, including fresh allowance.
3. Verify parallel requests against each supported database: no more than one
   active generation, no more than five successes, no duplicate settlement,
   and failed generation leaves capacity unchanged.
4. Contract-test API quota payload and frontend messages using the response
   returned by the backend, not a mock-only `window_days`.
5. Test a saved dashboard created by the actual generation path and confirm
   only its successful saved result counts. Test failure before/after model
   dispatch and idempotent completion.

## Evidence status

- **Verified in code:** constants, cooldown arithmetic, reservation lifecycle,
  failure release, API field list, and frontend `window_days` consumption.
- **Verified in test source:** cases summarized above.
- **Verified in prior Stage 2 execution evidence, not rerun in Pass A:** backend
  quota-focused tests and full backend suite passed in the last audit.
- **Unverified:** production concurrency, PostgreSQL behavior, user-visible
  wording after an actual browser/API flow, and whether the UI quota response
  remains consistent after current target changes.

No quota policy or implementation was changed.
