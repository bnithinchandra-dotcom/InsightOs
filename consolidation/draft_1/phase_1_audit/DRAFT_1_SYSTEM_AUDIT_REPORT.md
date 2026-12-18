# Draft 1 system audit report

Audit date: 2026-12-16. Current checkout; audit only.

**InsightOS is not ready for Draft 1 release.** This audit reports implementation and narrower test successes separately from complete product acceptance. No Phase 2 changes were made.

Frontend: 138 tests passed and build passed; lint has four warnings. Native backend full suite: 1285 passed, 47 failed, 5 skipped, 739 subtests passed. Backend is not green. Restricted-run ACL failures are separate from this native result. See D1-014/015/016 and individual test receipts for regression groups.

| Executive question | Evidence-based answer |
|---|---|
| 1. Can it start? | BROKEN for fresh desktop SQLite migration; actual Uvicorn startup additionally BLOCKED by current environment. Docker full-stack startup not tested. |
| 2. Register/login? | PARTIALLY VERIFIED: real ASGI register/profile/logout/login passed against separately created isolated metadata schema; no browser/first-install proof. |
| 3. Upload/manage data? | Metadata creation passed; desktop upload BROKEN (HTTP503 PostgreSQL locking required). |
| 4. ETL/EDA execute? | Implemented with component test evidence; complete persisted API workflow BLOCKED by upload. |
| 5. Verified analytics? | Deterministic calculation modules/tests exist; no full live API numerical/provenance acceptance established. Read unresolved test failures. |
| 6. LangGraph control? | Specialist graph integrated; whole request graph remains scaffold and durable desktop recovery is unverified. |
| 7. All three models through app? | No: tags exist, 8B actual runtime and 4B transport diagnostics timed out; 0.6B simple router response passed, not a presentation workflow. |
| 8. General questions? | Path implemented; actual bounded 8B probe returned provider_timeout, so useful-answer success not verified. |
| 9. Specialist handoffs? | Implemented graph/contracts; complete live evidence-preserving handoff not verified. |
| 10. Frontend actual state? | Real APIs wired; 138 component tests/build pass. Empty persistence passed; example/marketing metrics are not real user analytics. Browser integration unverified. |
| 11. Complete user workflow? | No passing complete browser/data/AI workflow in this audit. |
| 12. Second Windows laptop? | Not established: installer/bootstrap missing; no clean second-machine test. |
| 13. Top blockers? | SQLite migration, PostgreSQL-only locks/checkpointer, native dependencies/configuration, incomplete request graph and absent full-stack/model acceptance. |
| 14. Before Draft 1? | Resolve P0/P1 items, triage backend failures, pass supported-stack A-G/recovery/security checks and clean Windows installation. |
| 15. Implementation order? | Runtime decision ? bootstrap/dependencies/config ? upload/engines/storage ? test regression triage ? graph/recovery ? three-model acceptance ? browser integration ? installer/second laptop ? documentation. |

The required 16 deliverables are present, with additional route/symbol indexes, defect JSON, environment/model probes, isolated journey results and raw receipts/logs. Feature statuses use VERIFIED, PARTIALLY VERIFIED, IMPLEMENTED BUT UNVERIFIED, BROKEN, MISSING and BLOCKED with scope limits. No arbitrary completion percentage is reported.

Source review covered active modules and contracts; inventory is broader than content review. 70,511 files were listed, 352 active/config/docs files hashed, and three old temporary directory access failures recorded. Excluded dependencies/caches and historical artifacts were not exhaustively content-audited. Source preservation check found 0 changed/unreadable baseline files; inspect SOURCE_PRESERVATION_CHECK.json, with original baseline retained. Audit writes were confined to phase_1_audit. No training/notebook/dataset approval/model assignment/deployment changes were authorized or performed.

Read TEST_BASELINE.md for all attempts and unresolved backend results; FRONTEND_AUDIT.md for 138 passing tests/build versus browser limitations; DEFECT_REGISTER.md for prioritized corrections; DRAFT_1_COMPLETION_ROADMAP.md for exit gates. Backend source defects, environment blockers and suspected reliability/performance causes are distinguished. No test result is used as proof beyond its stated scope.
