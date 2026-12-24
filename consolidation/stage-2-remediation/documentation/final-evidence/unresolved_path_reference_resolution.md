# Unresolved Path Reference Resolution

## Result

The seven unresolved occurrences from the prior path audit were inspected in
their originating documents and checked against the primary, acceptance and
target trees, the preserved primary backup, and the relevant archive-generation
code. They resolve to three underlying causes: an explicitly external source
reference, a generated ZIP member, and a suffix-parser false positive. No
replacement paths were invented and no source or documentation files were
changed.

| # | Originating document | Referenced path | Finding and evidence | Disposition |
|---|---|---|---|---|
| 1 | Primary: `backend/QWEN3_FINE_TUNING_PREPARATION.md:173` | `backend/ml/train_susceptibility.py` | The paragraph is expressly a read-only review of the external `landslide-ai` commit `18a326ad81ffd46712aa73aaf283ec9febb79059`; the document links to that external repository and its file. The path is not a local InsightOS file in the three worktrees or preservation snapshot. | Classify as an external-repository reference, not missing InsightOS code. Keep the external URL/commit attribution; do not create or substitute a local path. |
| 2 | Acceptance: `backend/QWEN3_FINE_TUNING_PREPARATION.md:173` | `backend/ml/train_susceptibility.py` | Same external commit citation as occurrence 1; the path remains external in this worktree. | Same as occurrence 1. |
| 3 | Target: `backend/QWEN3_FINE_TUNING_PREPARATION.md:173` | `backend/ml/train_susceptibility.py` | Same external commit citation as occurrence 1; no local target implementation was found. | Same as occurrence 1. |
| 4 | Primary: `backend/training/finetuning/docs/training_export/README.md:74` | `kaggle/load_dataset.py` | This is an archive-generated member, not a checked-in source path. `training_export/pipeline.py` writes `kaggle/load_dataset.py` into the bundle (line 1165) and includes it in the required-member list (line 1342). `tests/test_training_export.py:223-225` reads that member from the ZIP and checks its loader/hash-verification content. | Classify as a generated ZIP artifact. The README's archive context is the destination; do not invent a repository path or add a replacement file. |
| 5 | Acceptance: `backend/training/finetuning/docs/training_export/README.md:74` | `kaggle/load_dataset.py` | Same generated-member behavior as occurrence 4; the generator and test evidence exist in the training-export source. | Same as occurrence 4. |
| 6 | Target: `backend/training/finetuning/docs/training_export/README.md:74` | `kaggle/load_dataset.py` | Same generated-member behavior as occurrence 4; the checked-in README describes content generated into a ZIP. | Same as occurrence 4. |
| 7 | Target: `consolidation/stage-2-remediation/hash_difference_review.md:32` | `backend/app/migrations/script.py` | The actual row at line 32 names `backend/app/migrations/script.py.mako`. The earlier `.py` extraction dropped the `.mako` suffix; the Alembic template exists under its complete filename. | Classify as a suffix-boundary/parser false positive. The correct existing path is `backend/app/migrations/script.py.mako`; do not create `script.py`. |

## Classification totals

- 3 occurrences: external-repository citation, not local code.
- 3 occurrences: generated training-export archive member, not a missing checked-in file.
- 1 occurrence: parser false positive caused by truncating the `.py.mako` suffix.
- Actual missing InsightOS implementation established by these seven occurrences: 0.

## Evidence boundaries

This review establishes the provenance and resolution of these references. It
does not validate the external repository's present availability, execute the
training-export generator, extract an archive, or alter any documentation.
