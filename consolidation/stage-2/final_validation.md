# Stage 1 and Stage 2 Evidence Reconciliation

## Independently verified

- Preservation manifest: 287,704 regular-file hashes were independently
  checked; no mismatch, missing path, extra path, or unverifiable entry was
  recorded.
- Refreshed source inventories: primary 149,561 entries; acceptance 9,249.
- Target inventory, including verified preservation entries: 297,932.
- Per-source comparison rows: 149,561 primary and 9,249 acceptance.
  - Primary: 4,175 identical, 747 different hashes, 144,639 missing from target.
  - Acceptance: 9,210 identical, 39 different hashes, none missing from target.
  - Target-only rows: 287,797, including 287,704 preservation entries.
- Git metadata is classified `ARCHIVE_GIT_METADATA` for all 5,446 primary and
  one acceptance metadata entries; none is an application-copy candidate.
- Separate primary and acceptance dispositions are in
  `primary_file_dispositions.csv` and `acceptance_file_dispositions.csv`.
- Latest backup comparison: acceptance matches all 9,249 current inventory
  entries. Primary has 344 current-only paths, 53 backup-only paths, and two
  changed paths relative to its preserved snapshot.
- Documentation inventory independently covers primary 51, acceptance 86, and
  target 122 entries. All 135 references previously marked unresolved were
  individually investigated; corrected parser results and candidate locations
  are in the documentation audit CSVs.
- Frontend tests: 18 files, 137 tests passed. Production build passed with 262
  modules transformed.

## Not verified in this audit

- Backend tests and disposable database migration: not run. The target Python
  environment lacks pytest, FastAPI, SQLAlchemy, Alembic, and LangGraph; package
  installation failed before validation could start.
- Prior backend and SQLite migration pass claims conflict with earlier
  no-tests/no-migrations statements and lack reproducible command logs. They
  remain unverified historical claims.
- PostgreSQL, Redis, MinIO, live Ollama, application/browser smoke tests,
  active database revisions, Tauri packaging, and backup/restore behavior were
  not exercised.

## Decisions and blockers

- A three-hour dashboard cooldown conflicts with user-facing "this week"/"next
  reset" copy.
- Primary and acceptance dashboard quota ledgers have incompatible schemas.
- Primary source contents have drifted from their verified snapshot; preserve
  both states and do not treat snapshot hashes as current-source hashes.
- Feature reconciliation has 32 areas; backend/runtime validation remains
  pending.

**Stage 3 readiness: BLOCKED. No Stage 3 work was performed or authorized.**
