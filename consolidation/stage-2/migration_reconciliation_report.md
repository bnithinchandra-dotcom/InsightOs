# Migration Reconciliation Report

## Static source evidence

Both source worktrees share the committed migration spine through
`d4b8e3f21a67`, but their dirty worktree revisions diverge:

| Worktree | Draft head | Static schema |
|---|---|---|
| Primary | `e8f4a91c6b20` | Integer-ID successful-generation ledger |
| Acceptance | `d6f458ac12e1` | String-ID reservation/status ledger, following the auth, cooldown, and stream revisions |
| Target | Contains the acceptance-style `d6f458ac12e1` revision | Source files only; applied database revision was not queried |

The primary ledger schema is:

`dashboard_generations(id INTEGER, owner_user_id INTEGER, dashboard_id VARCHAR, created_at DATETIME)`

The acceptance/target ledger schema is:

`dashboard_generations(id VARCHAR, owner_user_id INTEGER, status VARCHAR, reserved_until DATETIME, completed_at DATETIME)`

These schemas cannot be merged as competing revisions in one chain without a
forward conversion that preserves legacy successful-generation history.

## Compatibility risks

- Some source revisions use direct `ALTER COLUMN`/constraint operations that
  are not generally SQLite-portable; the current target source contains batch
  migration edits, but those edits were not executed here.
- Auth ownership backfill, stream-history classification, and reservation
  state require populated-data and bounded-upgrade validation.
- PostgreSQL-specific behavior, checkpoint persistence, and downgrade safety
  remain unverified.
- Do not infer the applied revision from the source head. No active SQLite or
  PostgreSQL database was read, upgraded, or downgraded.

## Conflicting migration reports

The prior `backend_test_report.md` claims a disposable SQLite upgrade through
`d6f458ac12e1` passed. The prior `final_validation.md` says no migration was
executed. No underlying migration command log is available in this audit, and
the current target environment lacks Alembic and SQLAlchemy. Therefore the
earlier pass claim is classified as **unverified historical evidence**, not a
confirmed result. No migration was executed during this audit.

## Safe disposition

1. Preserve the shared committed spine and all verified backups.
2. Do not copy or merge `e8f4a91c6b20` into the target chain.
3. Before any database work, identify the applied revision from disposable
   copies and select one authoritative quota schema.
4. Add only forward revisions with explicit conversion, retention, and
   downgrade policy.
5. Test empty, legacy, partially migrated, and populated disposable SQLite
   states. PostgreSQL validation requires a separately approved disposable
   service.

**Migration readiness: BLOCKED.**
