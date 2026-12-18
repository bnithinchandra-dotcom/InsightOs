# Stage 2 Remediation Report

Generated: 2026-12-08T20:00:27Z

## Counts

- Comparison union rows: 222030
- Missing records: 153828
- Hash-different records: 136
- Earlier manual-review records: 3474
- Manual-review overlap with missing: 3461
- Exact application-root missing records: 355
- Hash-difference records classified: 136
- Total relevant classification rows: 491
- Proposed merge candidates: 69
- Low-risk direct-copy candidates: 0
- Genuine source-model weight candidates preserved: 2

## Verification

- Source worktrees were read-only.
- Preservation backups were not modified.
- No source file was copied, merged or overwritten.
- Complete backend suite and frontend suite/build remain verification evidence.
- Model and adapter weights match source and preservation hashes.
- Disposable local SQLite health, login and workspace profile smoke passed.
- Mocked LangGraph milestone suite passed 27 tests.

## Final decision

No bulk pull is recommended. Stage 3 remains not authorized; the remaining infrastructure and live-model blockers are unresolved.
