# Stage 2 Missing and Unique Items

This report distinguishes **active same-path presence** from copies retained
under `_preservation`. All observations are read-only; no files were moved or
copied.

## Primary-only items needing attention

The current path matrix identifies 139,135 workspace rows with no same-relative
path in the active target. Most are dependency/cache or preservation-related
paths. It is not a count of unique authored project artifacts, and it does not
mean all bytes are lost: matching copies under preservation are separately
listed as `DUPLICATE` in the
[artifact inventory](./STAGE_2_ARTIFACT_INVENTORY.csv).

Noteworthy primary paths absent from their active target paths include:

| Path | Size | SHA-256 | Finding |
|---|---:|---|---|
| `backend/artifacts/qwen3-0.6b-hf-c1899de/model.safetensors` | 1,503,300,328 bytes | `f47f71177f32bcd101b7573ec9171e6a57f4f4d31148d38e382306f42996874b` | Primary-only Qwen3 0.6B weight file; exact copies verified in both primary snapshots. |
| `temp-06b-audit/adapter/adapter_model.safetensors` | 20,236,472 bytes | `5d871255e426be7d47ac91f7707c40ff08fb1207b3896fc69edfdc8a26029eab` | Primary-only adapter weight file; exact copies verified in both primary snapshots. |
| `data/data2/correction_history.jsonl` | 134,316 bytes | See CSV | Primary-only data/history artifact. |
| `docs/INSIGHTOS_END_TO_END_ROOT_CAUSE_AND_IMPLEMENTATION_PLAN.md` | 40,349 bytes | See CSV | Primary-only end-to-end implementation plan. |
| `docs/INSIGHTOS_END_TO_END_WORKFLOW_ACCEPTANCE_REPORT.md` | 10,260 bytes | See CSV | Primary-only end-to-end acceptance report. |

Other primary-only groups include:

- 22 Markdown paths absent from active target documentation, including the two
  listed above and historical, model, training, and evaluation documentation.
- Four dated Qwen3 live-benchmark output groups under
  `backend/artifacts/evaluation-results/qwen3-live-benchmark/`.
- QLoRA certification, semantic-audit, readiness, and validation reports under
  `data/data2/`.
- Versioned Qwen3 8B runtime evaluation documentation and reports under `data/`.
- Additional model metadata/tokenizer content and training-related files
  listed individually in the CSV.

The primary-only model weights and documentation have matching preservation
copies, but that does not make them active target files or resolve whether they
should be integrated.

## Acceptance-only items

The acceptance worktree contains 58 documentation paths not present in the
primary worktree. The prior documentation reconciliation found those acceptance
paths in the target. No acceptance file path was missing from the target in the
prior per-file reconciliation; it counted 9,210 exact hash matches and 39
same-path differences. The current filesystem walk has 9,248 acceptance files.

The 39 differences reported by the prior reconciliation comprised 19
dependency/cache files, 18 source-code files, and 2 other files. Resolve
authored-source differences through a separate reviewed reconciliation; do not
infer authority from the worktree name or Git branch.

## Target-only and preserved evidence

The current matrix reports 241 target paths with no matching source-worktree
path. This count includes target audit evidence, reports, and preservation
content; it does not mean there are 241 unique application features. Examples
include:

- `_preservation\Database\ACCEPTANCE_BACKUP_VALIDATION_REPORT_2026-12-09.md`
- `_preservation\Database\ACCEPTANCE_TOC_DISCREPANCY_INVESTIGATION_2026-12-09.md`
- `_preservation\Database\ACCEPTANCE_TOC_DISCREPANCY_RAW_2026-12-09.txt`
- Acceptance and original PostgreSQL dump/tar files and checksum sidecars
  under `_preservation\Database`.
- The existing primary and acceptance snapshot trees under `_preservation`.
- Prior Stage 1/2 consolidation inventories, reports, and evidence under
  `consolidation`.

The existing acceptance backup and TOC reports were not edited. Their current
SHA-256 values were captured before this report-generation phase and rechecked
afterward; see the main audit report. Database backups were not opened during
this Stage 2 filesystem audit.

## Same-path differences and unresolved identities

The matrix records 765 path rows as `PRESENT_DIFFERENT`, meaning at least one
same-path source/target hash differs according to the current or reused
inventory evidence. Important examples include:

- `.env.example`, `.github/workflows/ci.yml`, `alembic.ini`, and `pytest.ini`.
- `README.md`, `docs/architecture/system-design.md`,
  `frontend/README.md`, `backend/UPLOAD_FORMAT_POLICY.md`, and
  `backend/requirements.txt`.
- `backend/training/reference_eda/dataset_v1/train.jsonl`,
  `validation.jsonl`, and `held_out.jsonl`.

Do not overwrite one variant based only on timestamps, branch names, or file
names. Sensitive configuration hashes are withheld; inspect such files only
under an appropriately authorized, secret-safe review process.

## Interpretation and next action

The CSV is the path-by-path source of detail and includes root paths, file
sizes, available SHA-256 values, hash provenance, status, and duplicate
references. For each missing path, determine whether the artifact is required
at an active project path, whether a preservation copy is sufficient, and
whether it is safe to integrate. This report authorizes no copying, merging,
or deletion.
