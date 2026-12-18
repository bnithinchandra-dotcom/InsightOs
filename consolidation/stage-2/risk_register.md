# Risk Register

| Risk | Severity | Status | Mitigation |
|---|---|---|---|
| Applied migration revision unknown | Critical | Open | Do not connect to active databases; inspect disposable copies only |
| Primary/acceptance dashboard ledger schemas conflict | Critical | Open | Select one schema and define a forward data-preserving migration |
| Backend and migration pass claims conflict with no-run reports | High | Unverified | Capture reproducible command output in a dependency-ready environment |
| Backend dependencies unavailable in target environment | High | Blocked | Restore approved dependencies before running pytest/Alembic |
| Dashboard quota message promises weekly reset while code uses 3 hours | Medium | Confirmed mismatch | Update approved copy/policy before changing product behavior |
| Source worktrees are dirty and primary differs from preserved snapshot | High | Controlled | Keep sources/backups read-only; retain drift manifest |
| Docker services unavailable/not authorized | High | Deferred | Do not start Docker or containers during this audit |
| Live model behavior unverified | High | Deferred | No live inference or benchmark |
| Desktop packaging and backup/restore unimplemented or unverified | High | Open | Define runtime/storage design before implementation |
