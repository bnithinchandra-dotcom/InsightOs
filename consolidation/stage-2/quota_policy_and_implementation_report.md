# Quota Policy and Implementation Report

## Token quota

Static inspection of `backend/app/agent/account_budget.py` finds a 24,000-token
per-account limit and a five-hour cooldown. Missing usage is handled
conservatively, and stream reservations/settlement are persisted by account and
workflow.

## Dashboard quota

Static inspection of `backend/app/agent/dashboard_quota.py` finds five
successful generations and a three-hour rolling window/cooldown. Reservations
are separate from successful generations; failures release reservations, and
deleting a dashboard does not restore generation quota.

The denial copy says "this week's dashboard generations" and "after the next
reset" although the configured cooldown is three hours. This is a confirmed
documentation-to-code behavior mismatch; it was recorded, not changed.

## Test evidence

Focused account/dashboard test files exist, but backend pytest was not available
in the target environment and was not executed in this audit. Earlier reports
claim focused passes; their command logs are unavailable and the claims remain
unverified. Frontend tests/build results are recorded separately.
