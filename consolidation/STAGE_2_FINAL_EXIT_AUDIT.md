# InsightOS Stage 2 Final Exit Audit

## Decision

**FAIL - Phase 2 work is still required.**

The mandatory end-to-end acceptance workflow was not completed in the actual
browser UI. In addition, the final file reconciliation identifies 156
content-hash conflicts and 741 files needing review, primary and acceptance
migration heads differ, and the target shares Git administrative metadata with
the acceptance worktree. Phase 3 must not begin on this evidence.

## Scope and evidence standard

The audit used the consolidated target and inspected the two original worktrees
and three preservation snapshots read-only. No application source or target
documentation was edited. No Docker or external service was started. No branch,
history, or model artifact was modified. The new reports are audit outputs under
`consolidation/`.

Findings below are identified as **verified** (fresh commands or hashes),
**historical** (retained reports only), **reported** (prior audit evidence), or
**unverified** (not established by this audit). Historical results are not
treated as current unless rerun.

## Files and records inspected

The fresh inventory hashed every file in the six roots above. Focused content
inspection covered:

- Backend: `backend/app/main.py`, `backend/app/agent/api.py`,
  `backend/app/agent/dashboard_quota.py`,
  `backend/app/agent/account_budget.py`,
  `backend/app/agent/model_registry.py`, `backend/app/database.py`,
  `backend/app/local_runner.py`, `backend/app/storage.py`,
  `backend/app/storage_init.py`, `backend/app/service_health.py`,
  `backend/alembic.ini`, `backend/app/migrations/env.py`, and the quota,
  integration-gate, and CSV-dependent backend tests.
- Frontend: `frontend/README.md`, `frontend/vite.config.js`,
  `frontend/src/Dashboards.jsx`, `frontend/src/api.js`, and the frontend test,
  lint, and build outputs.
- Consolidation evidence: prior file and feature reconciliation matrices,
  unresolved-reference investigation, primary-only documentation hash report,
  documentation behavior-verification CSV, final documentation-readiness
  report, migration and quota reports, and model-preservation/WSL provenance
  reports. No additional inspection of the original WSL training environment
  was performed.

The inventory contains path, status, size, and SHA-256 evidence for all files;
content inspection was limited to files relevant to this audit.

## Summary findings

| Area | Finding |
|---|---|
| Preservation | SHA-256 inventory covered 456,838 file/link records across six roots with zero hash or presence errors. The newest primary snapshot matches all current non-Git project files. The older primary snapshot has incomplete current coverage. |
| Reconciliation | The 158,998-row [file reconciliation](./STAGE_2_FINAL_FILE_RECONCILIATION.csv) separates both sources from target-only audit files and preservation snapshots. It records 156 conflicts and 741 needs-review dispositions. |
| Git metadata | The target and acceptance worktree resolve to the same Git administrative directory, branch, and HEAD. Git mutation was avoided. |
| Migrations | Fresh SQLite upgrades succeeded separately for primary at `e8f4a91c6b20` and target/acceptance at `d6f458ac12e1`. These are different heads; no populated database conversion or production database state was tested. |
| Tests | Frontend tests/build and the corrected default-runtime backend suite passed. PostgreSQL/MinIO integration tests and a CSV-dependent test were skipped. |
| Quotas | Backend tests and implementation verify five successful dashboard generations with a three-hour cooldown and the 24,000-token/five-hour account limit. Frontend/backend dashboard quota messaging still contradicts that policy. |
| Documentation | The 135-row reference investigation comprises 134 non-candidate records plus one unverified related-implementation candidate. All 22 primary-only Markdown records match their preservation hashes but are absent from active target documentation. |
| Models | Two primary model-weight files hash-match both primary backups but are absent from the target. The target registry maps Ollama model IDs, not these local weight files. |
| UI acceptance | The local frontend and backend returned HTTP 200 on smoke endpoints, but no browser UI was operated, no account was registered, and no screenshots or dataset workflow evidence exists. |

## Correction to the previous file-count comparison

The prior `file_reconciliation_matrix.csv` had 446,607 rows and labeled
287,797 rows `TARGET_ONLY`. That total included all 287,704 files inside the
three preservation snapshots as target-only content. The fresh comparison
keeps those snapshots separate and inventories both original worktrees
independently; its target-only count is 132 physical files plus the
`_preservation` directory marker. The snapshots remain fully hash-verified in
the preservation evidence rather than being conflated with target files.

## Documentation and historical-report reconciliation

- The prior reference-investigation CSV has 135 occurrence rows. One row is
  `RELATED_IMPLEMENTATION_CANDIDATE` for `backend/app/agent/model_budget.py`;
  the candidate `account_budget.py` is related but equivalence is unverified.
  The remaining 134 rows include resolved parser/URL/base-path cases as well as
  missing historical code or outputs. They are not 134 verified missing
  application files.
- The later seven-reference final-evidence report is a separate, narrower
  investigation and records its seven outcomes independently.
- The prior behavior-verification CSV said backend tests and migrations were
  not run. This audit supersedes that status only for the fresh disposable
  SQLite and unit-test runs documented in
  [test evidence](./STAGE_2_FINAL_TEST_EVIDENCE.md); it does not establish a
  populated deployment database or UI behavior.
- The two proposed unique documents remain absent from the target. Their source
  hashes match the primary preservation snapshot. Preserve them and review for
  sensitivity and historical context before deciding whether either belongs in
  active documentation.

## Final deliverables

- [File reconciliation](./STAGE_2_FINAL_FILE_RECONCILIATION.csv)
- [Backup hash exceptions](./STAGE_2_FINAL_BACKUP_HASH_EXCEPTIONS.csv)
- [Preservation verification](./STAGE_2_FINAL_PRESERVATION_VERIFICATION.md)
- [Test evidence](./STAGE_2_FINAL_TEST_EVIDENCE.md)
- [Blockers](./STAGE_2_FINAL_BLOCKERS.md)
- [E2E acceptance report](./STAGE_2_E2E_ACCEPTANCE_REPORT.md)
- [E2E workflow evidence](./STAGE_2_E2E_WORKFLOW_EVIDENCE.md)
- [E2E failures and blocked steps](./STAGE_2_E2E_FAILURES.md)
- [E2E screenshots directory](./STAGE_2_E2E_SCREENSHOTS/) (empty; no UI screenshots were captured)

No Phase 3 work was started or authorized.
