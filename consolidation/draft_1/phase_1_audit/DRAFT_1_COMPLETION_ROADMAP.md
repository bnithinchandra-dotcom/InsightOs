# Executable Draft 1 completion roadmap

Audit date: 2026-12-16. Current checkout; audit only.


This is a proposed implementation sequence, not authorization to start Phase 2. No application corrections were made.

| Order | Work package / dependencies | Exit evidence |
|---|---|---|
| 1 | Decide one supported local runtime: PostgreSQL initially fits existing locks/checkpoints. Reconcile desktop database/storage design (D1-001/002/003). | Written supported stack, migration compatibility and real concurrency design |
| 2 | Reproducible dependency/configuration/secrets/bootstrap and frontend serving; native/container model endpoints (D1-005/006). | Clean environment starts actual server, migrates, health checks, shuts down and restarts |
| 3 | Fix bootstrap/core data blockers without mocked locks; verify storage boundaries (D1-001/002/011). | Existing fixture upload, parse/profile/preview, normalize, cleaning approval, quality, EDA and deletion/recovery on supported stack |
| 4 | Triage backend assertion failures independently of sandbox errors; retain failing evidence. Verify deterministic numerical and provenance contracts. | Relevant complete suites and isolated PostgreSQL/MinIO integration pass; no silent skips |
| 5 | Integrate request lifecycle under LangGraph, durable checkpoints and execution ownership (D1-003/004/010). | Node traces for general/data/clarification/failure/follow-up; exactly-once restart/resume |
| 6 | Verify existing 8B/4B/0.6B models through actual API; measure cold/warm latency and memory (D1-007). | Correct 8B decisions, real calculations, constrained 4B evidence, validated 0.6B chart; explicit timeout behavior |
| 7 | Complete browser A-G, navigation/buttons/empty/error/loading/refresh/responsive and two-user boundaries (D1-008/013). | Reproducible real browser traces and actual persisted state; no example metrics counted as user data |
| 8 | Package local web launcher, installer, diagnostics, backup/restore, update/rollback (D1-009), then consider hybrid shell. | Signed/reproducible package and successful second-laptop install/run/update/uninstall |
| 9 | Refresh architecture/setup/security docs (D1-012); freeze release evidence. | Source/version hashes, test receipts, known limits and supported hardware measured on target machines |

Do not train, swap models, change dataset approvals or use Kaggle evidence to bypass application gates. No arbitrary completion percentage or calendar estimate is justified. Release acceptance requires all core journeys on supported stack and target Windows installation, not only unit tests/builds.
