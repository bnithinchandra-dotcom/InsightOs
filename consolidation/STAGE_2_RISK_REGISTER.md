# Stage 2 Preservation Risk Register

Risk ratings indicate preservation/reconciliation priority, not exploitability.
All findings are read-only and no corrective actions were applied.

| ID | Risk | Finding and evidence | Impact | Recommended next action |
|---|---|---|---|---|
| R1 | **CRITICAL** | Acceptance and target resolve to the same Git directory and common directory under the primary repository. Both use `integration/langgraph-acceptance` at `2007af24a80fde574c507de2b9946b490ee941c9`; a stale/prunable worktree registration was previously observed. | Git operations against either path may affect shared administration; repository state cannot be treated as isolated. | Keep all three worktrees read-only until an approved isolation plan resolves the shared administration safely. Do not prune or repair as part of this audit. |
| R2 | **HIGH** | Primary Qwen3 0.6B `model.safetensors` (1,503,300,328 bytes) and adapter weights (20,236,472 bytes) have no active target path. Exact copies exist in both primary preservation snapshots. | Model/runtime or training workflows that require these exact weights may not be reproducible from the active target. | Retain verified source snapshots; have the model owner decide whether to stage these exact artifacts and define provenance/runtime mapping. Do not infer identity from Ollama tags. |
| R3 | **HIGH** | Twenty-two primary-only Markdown paths are absent from active target documentation; two end-to-end planning/acceptance documents are called out in the companion report. | Relevant technical decisions or acceptance evidence may be unavailable at active target paths. | Review each document for sensitivity, currency, and historical context before any separately authorized integration. |
| R4 | **HIGH** | Same-path hashes differ across source and target for authored code/configuration/docs/data. The prior target reconciliation found 747 primary and 39 acceptance same-path differences; the current matrix records 765 differing path rows across the union. | Selecting one version without semantic review can discard behavior or data. | Use the current CSV and prior conflict records for a file-by-file, owner-approved reconciliation; preserve both variants until decision. |
| R5 | **HIGH** | `train.jsonl`, `validation.jsonl`, and `held_out.jsonl` in `backend/training/reference_eda/dataset_v1/` differ by hash across workspaces. Six data/evaluation artifacts were previously assigned preservation/archive dispositions. | Training/evaluation results may be tied to a different dataset snapshot than expected. | Establish dataset provenance, intended split, and report linkage before use; do not retrain or overwrite data during preservation work. |
| R6 | **HIGH** | Git reports 36/84/92 modified paths (primary/acceptance/target) and extensive untracked/ignored content. Fourteen training/evaluation paths are reported modified in acceptance and target although their hashes match the prior inventory; cause remains unresolved. | Status output and saved inventory evidence do not yet explain all workspace state. | Preserve status evidence and investigate only in a separately authorized, non-destructive review. Do not assume ignored files are disposable or statuses are clean. |
| R7 | **HIGH** | The current inventory reuses target hashes when path and size match a prior inventory; 73 newly observed or size-changed target files were freshly hashed. | A same-size content change after the earlier inventory may not be detected by the reused hash. | Before any destructive or irreversible consolidation, perform an approved fresh SHA-256 pass over all relevant files or at least all high-risk/reviewed paths. |
| R8 | **MEDIUM** | User-level Ollama and Hugging Face model caches are present, including Ollama Qwen3 tags and a partial Qwen3 0.6B cache blob. Project ownership and exact checkpoint identity are unverified. | A machine cache could be mistaken for project-owned or complete model content. | Confirm ownership/provenance and model digest without treating an Ollama tag as a Hugging Face checkpoint identity. |
| R9 | **MEDIUM** | No SQLite database/WAL/SHM file was found in the workspaces or at the inspected default application-data location; database backups exist under `_preservation\Database`. | Absence of local SQLite files does not establish absence or consistency of an external/live database. | Treat existing logical backups as preservation evidence only; any live database investigation requires separately authorized endpoint/access and a safe backup plan. |
| R10 | **MEDIUM** | Target-only paths include preservation snapshots and extensive audit/evidence outputs; the current 241 target-only count is not an application-feature count. | A path-count summary can overstate unique application content or confuse preserved copies with active target files. | Use exact paths and status meanings in the CSV; keep preservation copies separate from active-source integration decisions. |
| R11 | **MEDIUM** | Documentation path/reference checks and prior ZIP central-directory checks do not prove that every instruction, dataset, archive, or model is semantically current or usable. | Historical or incomplete artifacts could be mistaken for current runbooks or validated assets. | Keep historical status explicit; validate semantic applicability only in a later, authorized review. |
| R12 | **LOW** | No `.gitmodules`, submodule entries, or Git LFS pointer files were found in the prior inspection. No unreadable paths or links were found in the current walk. | No specific submodule/LFS preservation issue was evidenced, but absence is bounded by the inspected paths. | Recheck only if repository configuration or newly discovered paths indicate submodule/LFS use. |

## Overall risk posture

**High risk; not ready for automated integration or cleanup.** Shared Git
administration, extensive modified/untracked/ignored state, primary-only model
weights and documentation, cross-workspace source/data differences, and partial
fresh-hash coverage require human review. The highest-priority actions are
preserving all originals and backups, resolving Git isolation in a separately
approved operation, and reviewing the exact model/data/documentation differences
without overwriting any variant.

No new backup was created, no existing backup was changed, and no source,
database, volume, container, model, or Git metadata was modified by this
audit.
