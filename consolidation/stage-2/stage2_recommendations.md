# Stage 2 Recommendations

## Recommended consolidation disposition

Use the primary checkout as the future implementation branch location and source
baseline. Treat the acceptance checkout as a read-only reference until the
identity, quota, token and migration decisions are approved.

Do not copy whole directories or merge the acceptance dirty tree wholesale.
Integrate reviewed slices after a clean baseline and disposable-database test plan.

## Priority sequence

1. Reproduce missing test dependencies and establish a baseline test command.
2. Decide local identity and ownership before route integration.
3. Reconcile migration spine and dashboard ledger; make a unified forward chain.
4. Integrate storage abstraction/local desktop runtime.
5. Integrate LangGraph and local durable recovery only with a concrete checkpoint
   strategy.
6. Add measured/estimated token policy only after model-backed workflow validation.
7. Integrate cleaning/provenance/dashboard and frontend slices.
8. Implement Tauri 2 and backup/restore.

## Stop conditions

Do not integrate or migrate while active PostgreSQL/SQLite data contents are
unknown, the migration heads conflict, or model validation and live hardware
limits are unverified.
