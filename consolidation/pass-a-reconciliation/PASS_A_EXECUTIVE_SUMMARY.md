# InsightOS Stage 2 — Pass A Executive Summary

## Conclusion

**Stage 2 cannot pass yet. Phase 2 reconciliation and verification remain
required.** Pass A was an investigation only. No application source,
migrations, product documentation, model, database, or original-worktree
files were changed; only the nine requested Pass A audit reports were
created or updated. No services were started.

## What this pass examined

- The flagged source-code rows in
  `consolidation/STAGE_2_FINAL_FILE_RECONCILIATION.csv`: 119 conflicts and 39
  needs-review rows. The per-file three-tree comparison is in
  `PASS_A_SOURCE_CODE_CONFLICT_MATRIX.csv`.
- Git worktree metadata for primary, acceptance, and target.
- All three Alembic revision graphs and quota revision schemas.
- Account token quota implementation/tests, dashboard quota implementation,
  API/UI contract evidence, and prior Stage 2 execution reports.
- Existing local filesystem storage implementation and the previously
  documented upload-route storage path.
- Preserved model hashes and the prior model preservation/runtime registry
  audit; the original training environment was not investigated in Pass A.
- The 22 primary-only Markdown dispositions and two unique end-to-end reports.
- Browser automation availability and prerequisites for the blocked E2E run.

## Major findings

| Area | Finding | Evidence status |
|---|---|---|
| Worktree isolation | Target and acceptance `.git` pointer files reference the same worktree administrative directory, branch `integration/langgraph-acceptance`, and HEAD `2007af24a80fde574c507de2b9946b490ee941c9`. Git also reports a stale registered worktree location. Most likely the target inherited/copied acceptance Git metadata, but the exact creation command is unknown. | Verified pointer/metadata; creation mechanism inferred. |
| Source reconciliation | There are 158 flagged source-code rows: 119 differing-content conflicts and 39 needs-review entries. Some are active runtime files; others are archived snapshots, training packages, tests, or fixtures and should not be treated as current application implementation. See the matrix for all paths and authority recommendations. | Verified row counts; semantic triage recorded per row in the matrix. |
| Migrations | Primary has `e8f4a91c6b20`; acceptance and target have `d6f458ac12e1`. They diverge after `d4b8e3f21a67` and create incompatible dashboard-generation ledgers. A bare merge is unsafe. | Verified graph and source operations; populated-database conversion unverified. |
| Quotas | Backend code enforces 24,000 tokens/user with a five-hour cooldown and five successful dashboard generations with a three-hour cooldown. Failed dashboard attempts release reservations. Dashboard text says “this week” and frontend expects absent `window_days`. | Verified implementation/test source; prior backend suite passed, not rerun in Pass A. |
| Local storage | Primary upload routes delegate to the shared storage factory; target and acceptance routes construct MinIO directly, while target desktop initialization/health select filesystem storage. Target desktop Redis health reports available without connecting. | Verified by direct source comparison; no upload attempted. |
| Models | The target Ollama registry routes model IDs by specialist role; preserved primary model-weight files are absent from active target paths, and no Hugging Face/PEFT loader path was found under `backend/app`. | Registry and source mapping verified; preservation hashes come from the final preservation report; no model was loaded or inference run. See `PASS_A_MODEL_RUNTIME_MAPPING.md`. |
| Documentation | All 22 primary-only Markdown records match the latest primary backup hash and are absent from target active paths. The two end-to-end reports contain unique historical information; they need sensitivity review and code revalidation before any active use. | Hash/presence verified by existing CSV; recommendations provided. |
| E2E | Computer Use is available and Chrome is open, but no app page was inspected or used. No suitable raw sample or approved model provider was identified in prior evidence; local upload is unresolved. | Tool/browser presence verified; actual acceptance remains unperformed. |

## Git risk and safe isolation direction

The target's `.git` file and acceptance's `.git` file both point to
`C:/Users/NITHIN/Desktop/InsightOs/.git/worktrees/InsightOs-acceptance`.
`git rev-parse` resolves the same administrative directory and common object
directory from both paths. Their branch and HEAD match. Ordinary edits affect
different physical files, but Git index, branch/ref, HEAD/worktree metadata,
locks, and commits are not independent; Git operations from the target could
therefore interfere with acceptance status or branch state.

The `.git` pointer plus the worktree registry's stale expected path makes
“target copied from or manually pointed at acceptance worktree metadata” the
best explanation, not a proven historical command. Do not isolate by adding a
worktree to the original repository: that changes shared Git administration.
The safest future option is a fresh, independent clone/repository at a new
staging path from an agreed commit, with `--no-hardlinks` or a fully separate
object database, then selectively transfer only reconciled target files.
Preserve the current target and both originals until that staged repository is
verified. This isolation was not performed.

## Recommended authority by major behavior

- **Migrations and quota ledger:** provisionally prefer the acceptance/target
  reservation/status-ledger behavior (`d6f458ac12e1`) because it supports
  reservations and successful settlement; preserve and convert primary
  successful-generation history. Do not apply a naive merge.
- **Account budget:** retain the 24,000-token/five-hour policy, persisted
  reservation and conservative settlement behavior; align UI messaging with
  actual API fields.
- **Storage:** use one injected storage abstraction for bucket initialization,
  health, uploads, downloads and deletion; desktop must use filesystem storage
  end-to-end. Validate route-level behavior before E2E.
- **Models:** preserve the existing weights/adapters/tokenizers. Use a
  registry-to-artifact mapping only after verifying exact model identity and
  runtime loader support; do not silently substitute Ollama IDs for local
  checkpoints or assume the artifacts are equivalent.
- **Source-code files:** follow row-specific behavior evidence and tests in
  `PASS_A_SOURCE_CODE_CONFLICT_MATRIX.csv`, not timestamps or source branch
  names.

## Outstanding blockers

1. Establish an independent Git administration for the target without
   changing either original worktree.
2. Resolve high-risk runtime conflicts and make explicit retain/archive
   decisions for non-runtime rows.
3. Design and test data-preserving migration paths from both heads.
4. Unify the desktop upload routes with filesystem storage and prove an actual
   file round trip; also make health distinguish disabled Redis from a
   connected/healthy service.
5. Confirm an approved raw sample dataset and model provider.
6. Complete account registration/sign-in, dashboard generation, questions,
   graph edits, refresh persistence, quota verification, screenshots, and
   safe cleanup in a controlled browser session.
7. Decide active versus historical documentation placement after sensitivity
   screening.

## Evidence boundary

This pass did not rerun test suites or migrations. The previous Stage 2 final
audit recorded 1,263 backend tests passed and four skipped, 137 frontend tests
passed, a successful frontend build, and separate fresh SQLite upgrades to
each source head. Those results are prior-audit execution evidence; they do not
establish PostgreSQL, populated-database conversion, or UI acceptance. Older
Stage 2 reports conflict with those later results and are explicitly treated
as superseded where the newer command evidence is available.

Original worktrees, backups, target application files, databases, Git history,
and model artifacts were not modified. No Phase 3 work was started.
