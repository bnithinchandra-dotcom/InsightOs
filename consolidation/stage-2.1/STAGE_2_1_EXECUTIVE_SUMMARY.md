# Stage 2.1 Executive Summary

## Final status

**VERIFIED WITH LIMITATIONS**

No source or target application files were copied, modified, deleted, or renamed. The only persistent changes created by this stage are the six required reports under `consolidation/stage-2.1/`.

## Critical results

- The Qwen3 0.6B base weight was independently verified at 1,503,300,328 bytes and SHA-256 `f47f71177f32bcd101b7573ec9171e6a57f4f4d31148d38e382306f42996874b` in the primary and both primary snapshots.
- The adapter weight was independently verified at 20,236,472 bytes and SHA-256 `5d871255e426be7d47ac91f7707c40ff08fb1207b3896fc69edfdc8a26029eab` in the primary and both primary snapshots.
- The base and adapter package metadata is mostly present and consistent. `special_tokens_map.json` and an adapter-side generation config/special-token map are missing. The synthetic adapter is explicitly non-production and lacks complete deployment/evaluation provenance.
- Exactly 22 primary-only Markdown paths were reconciled; all source hashes match a preservation copy and all active target paths are absent.
- The two high-priority end-to-end documents contain unique historical workflow diagnosis and failed acceptance evidence. Neither was copied or edited.
- Primary and acceptance/target `dataset_v1` variants have different hashes but identical parsed record IDs and no parsed-record additions, removals, changes, duplicate IDs, or malformed records.
- `correction_history.jsonl` has 30 valid records and 30 unique `example_id` values. It is present in primary and snapshots only, not acceptance/target.
- Dataset reports state that the 250 synthetic examples remain draft-only, 0 are approved, and fine-tuning is not authorized.

## Safety and final validation

- Original primary source files remain unchanged.
- Acceptance original source files remain unchanged.
- All inspected model weights retain their original SHA-256 values.
- All inspected dataset files retain their original SHA-256 values.
- No Git metadata, branch, remote, index, worktree registration, or worktree content was changed as part of this verification.
- No migration or database service was initialized.
- No PostgreSQL backup, validation database, Docker volume, container, or service was modified.
- No model training, quantization, conversion, merging or inference was performed.
- No source/dataset/model files were copied or deleted.
- No dependencies were installed.

## Unverifiable items

- Complete model provenance: exact adapter base revision and relationship to the preserved full HF weight.
- A reproducible final 0.6B checkpoint or production training run.
- Dataset authority: which `dataset_v1` serialization is authoritative.
- A complete evaluation run linking checkpoint, adapter, dataset hashes, metrics and code revision.
- Live database/object-store persistence for the acceptance workflow.
- Exact provider-side timeout cause and browser cancellation behavior.
- Identity or provenance of 4B/8B Ollama entries.

## Required artifacts

Created under `consolidation/stage-2.1/`:

1. `STAGE_2_1_MODEL_ARTIFACT_VERIFICATION.md`
2. `STAGE_2_1_DOCUMENTATION_RECONCILIATION.md`
3. `STAGE_2_1_DATASET_DIFFERENCE_REPORT.md`
4. `STAGE_2_1_MODEL_DATA_PROVENANCE.md`
5. `STAGE_2_1_VERIFICATION_MANIFEST.csv`
6. `STAGE_2_1_EXECUTIVE_SUMMARY.md`

No Stage 2.2 or recovery/copy operation was begun.

**STATUS: VERIFIED WITH LIMITATIONS**
