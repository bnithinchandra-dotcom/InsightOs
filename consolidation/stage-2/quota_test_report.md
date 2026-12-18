# Quota Test Report

## Implementation evidence

- Account budget code sets a 24,000-token limit and a five-hour cooldown.
- Dashboard quota code allows five successful generations and configures a
  three-hour rolling window/cooldown with reservation and settlement state.
- Focused test files exist for account budget and dashboard reservation,
  failure, concurrency, reset, and account isolation.

## Documentation-to-code finding

Dashboard quota denial strings say "this week's dashboard generations" and
"after the next reset", while the implementation's configured cooldown is
three hours. The constants match the documented numeric policy, but the
user-facing reset wording does not. This is recorded as a behavioral mismatch;
no application code was changed as part of this evidence repair.

## Execution status

Backend quota tests were **not run in this audit**. The target environment lacks
pytest and required backend packages, and dependency installation failed before
pytest became available. Earlier report claims of 36 passing focused tests are
unverified historical evidence because the underlying logs could not be
reproduced. See `backend_test_report.md`.
