# Pass A — Migration Reconciliation

## Finding

**BLOCKED.** The two worktree histories share a schema-migration ancestor at
`d4b8e3f21a67`, then diverge. Primary ends at `e8f4a91c6b20`; acceptance and
target end at `d6f458ac12e1`. No active or populated database was read in this
Pass A. The earlier Stage 2 audit separately upgraded disposable empty SQLite
databases to each respective head; that does not prove a populated-database
conversion or a single safe head.

## Revision ancestry

The shared migration spine is:

```text
8eb5df4b59e5
  -> c48f2a10b79d
  -> ac7f4206a1d3
  -> d31f82a4be21
  -> f27ab95d8c31
  -> a18c37e9b4d2
  -> b27c49e1d8f3
  -> 752e414cdd68
  -> c91d24fb0a53
  -> da7304d9fe22
  -> e4a2d7c91b60
  -> 7a94c21b6e3f
  -> d4b8e3f21a67
```

From that common ancestor, the current graphs are:

```text
Primary:    d4b8e3f21a67 -> e8f4a91c6b20

Acceptance: d4b8e3f21a67 -> e71b92af460c -> af134abe7230
                                      -> b42f20ce18a7
                                      -> c21c0f1e2a73
                                      -> d6f458ac12e1

Target:     same revision ancestry as acceptance
```

| Revision | Present in | Schema/data effect | Dependency |
|---|---|---|---|
| `e8f4a91c6b20` | Primary only | Creates a successful-dashboard ledger with integer ID, owner, optional dashboard ID, and `created_at`; indexes owner/time. No reservation state or user cooldown column. | `d4b8e3f21a67` |
| `e71b92af460c` | Acceptance and target | Adds password/disabled user fields, `auth_sessions`, nullable conversation owner and index/FK; backfills only ownership supported by parent records and excludes workflow-owner conflicts. | `d4b8e3f21a67` |
| `af134abe7230` | Acceptance and target | Adds per-user model token usage and model cooldown columns. | `e71b92af460c` |
| `b42f20ce18a7` | Acceptance and target | Adds stream-test conversation marker and model stream reservation ID/expiry; classifies past stream-test conversations using message/workflow evidence. | `af134abe7230` |
| `c21c0f1e2a73` | Acceptance and target | Adds conversation history class and workflow stream receipt, dispatch, settlement, and finalization state; classifies records as normal, stream-test, or legacy-unverified. | `b42f20ce18a7` |
| `d6f458ac12e1` | Acceptance and target | Adds dashboard cooldown column and reservation/success ledger with string ID, status, reservation expiry, completion time, and owner/status indexes. | `c21c0f1e2a73` |

These are different quota schemas, not merely different revision names. The
primary ledger uses `created_at` and represents successful generations only.
The acceptance/target ledger represents in-flight reservations and settled
successes/failures. A naive merge that runs both quota revisions attempts to
create `dashboard_generations` twice and cannot preserve equivalent data
without an explicit conversion.

## Common revision content and portability

Matching revision IDs do not guarantee identical migration source. The file
reconciliation flags common migration files for source/target content
reconciliation, including the dataset normalization, ingestion idempotency, and
quality-analysis revisions. Compare the exact upgrade and downgrade behavior
for those files before using one worktree's revision content with a database
stamped at the same ID. The earlier migration report also records direct
constraint/column operations with SQLite portability concerns; the Stage 2
fresh SQLite upgrades are evidence only for the exact target and primary
source trees used then.

## Recommendation

Do not copy `e8f4a91c6b20` into the target as-is and do not create a bare
Alembic merge revision. The richer `d6f458ac12e1` branch is the best-supported
target behavior because it contains authenticated ownership, token cooldown,
stream accounting, and dashboard reservation/settlement. This is a
provisional schema recommendation, not authorization to discard primary
generation history or to skip data-conversion design.

Before any migration change:

1. Inventory, without touching live data, which revisions occur in any
   deployment database. The audit has no deployment-database evidence.
2. Freeze the intended canonical schema and document every old-head upgrade
   path. Preserve primary successful-generation IDs/dashboard IDs/timestamps
   when translating them into the final success-ledger representation.
3. Keep reservation and cooldown state, owner scoping, auth-session state,
   stream-test classification, and workflow settlement data. Define a
   deterministic policy for setting cooldown when historical primary rows
   already exceed the current rolling allowance.
4. Create an explicit forward-compatible bridge/merge design that handles
   empty databases and databases at either source head. Do not silently drop,
   relabel, or duplicate ledger rows. Preserve the legacy dashboard reference
   in the canonical table or a separately retained mapping if the canonical
   schema otherwise omits it.
5. Test only disposable copies: empty root; database at every old head;
   populated fixtures with 0/1/5/>5 recent successes; active/expired
   reservations; duplicate IDs; owner/auth conflicts; stream-test and
   legacy-unverified histories; failed and completed workflows. Assert schema,
   foreign keys, row counts, quota results, and idempotent restart.
6. Exercise supported SQLite upgrade paths and run PostgreSQL validation only
   in a separately authorized disposable service. Verify downgrade behavior
   for active reservation/finalization state; a downgrade may need to be
   explicitly unsupported.

## Evidence classification and limits

- **Verified in this Pass A:** revision/down-revision values read from the
  three migration directories; unique IDs and table/column operations in the
  primary quota migration and acceptance/target auth, token, stream, and
  dashboard quota migrations.
- **Verified in prior Stage 2 audit, not rerun here:** separate fresh SQLite
  upgrades reached primary `e8f4a91c6b20` and target
  `d6f458ac12e1`.
- **Unverified:** applied state of any populated database, deployed database
  ancestry, real data conversion, PostgreSQL behavior, and whether every
  conflicting common migration is safe when paired with its counterpart.

No migration, database, or source file was changed in this investigation.
