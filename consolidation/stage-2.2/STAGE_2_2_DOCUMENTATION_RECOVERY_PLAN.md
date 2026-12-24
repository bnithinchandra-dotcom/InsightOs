# Stage 2.2 Documentation Recovery Plan

## Priority 1: End-to-end documents

| Document | Current target | Classification | Recovery recommendation |
|---|---|---|---|
| `docs/INSIGHTOS_END_TO_END_ROOT_CAUSE_AND_IMPLEMENTATION_PLAN.md` | No active file | Active project documentation candidate, with historical findings | Recover only after a technical revalidation against the current implementation. Preserve an explicit historical-status notice. Do not overwrite another file. |
| `docs/INSIGHTOS_END_TO_END_WORKFLOW_ACCEPTANCE_REPORT.md` | No active file | Historical acceptance evidence | Prefer recovery to historical/acceptance documentation or an archive, not as a current pass. Retain the failed-workflow verdict and do not present it as approval. |

Sources and hashes:

- Primary: `C:\Users\NITHIN\Desktop\InsightOs\docs\INSIGHTOS_END_TO_END_ROOT_CAUSE_AND_IMPLEMENTATION_PLAN.md`, 40,349 bytes, SHA-256 `52e67e804ddcb6e1cd4b54452295e1a7279533a93100fe308ab7b6b00d8250f4`.
- Primary: `C:\Users\NITHIN\Desktop\InsightOs\docs\INSIGHTOS_END_TO_END_WORKFLOW_ACCEPTANCE_REPORT.md`, 10,260 bytes, SHA-256 `a348830fe227d19f9912ca633c4372b52fc60f6d60518e69c410643cea923e2c`.
- Both match the `primary-20261208T174303Z` preservation copies.

## Priority 3: Remaining 20 Markdown files

No remaining file is recommended for active recovery at this stage. The 20 files classify as:

### Historical evaluation evidence

- Four live-benchmark `benchmark_summary.md` files under `backend/artifacts/evaluation-results/qwen3-live-benchmark/`.
- Seven 8B runtime/evaluation README/report files under `data/`.
- `data/qwen3-8b-baseline-human-validation-v1.md`.
- `data/README_v2_5_0.md`.

### Generated reports

- `data/data2/QLORA_V2_DATASET_CERTIFICATION_REPORT.md`.
- `data/data2/QLORA_V2_FULL_SEMANTIC_AUDIT_REPORT.md`.
- `data/data2/QLORA_V2_READINESS_REPORT.md`.
- `data/data2/QLORA_V2_VALIDATION_RESULTS.md`.
- `data/Runtime_Evaluation_Report_v2_5_0.md`.

### Model provenance

- `backend/artifacts/qwen3-0.6b-hf-c1899de/README.md` is an upstream model card and 0.6B artifact reference.
- `temp-06b-audit/adapter/README.md` is a synthetic adapter model card and must remain marked non-production.
- `data/insightos-qwen3-8b-baseline-kaggle-handoff-v5/README.md` is a historical model handoff.
- `data/InsightOS_Backup_2026-11-05/finetuning/README.md` is a platform-specific historical runbook.

The complete row-by-row source, size, hash, destination and recommendation are in `STAGE_2_2_RECOVERY_CANDIDATE_MANIFEST.csv`.

## Documentation recovery sequence

1. Create no new active documentation until an owner approves revalidation.
2. If approved, stage the implementation plan as historical/diagnostic documentation and separately preserve the acceptance report as failed historical evidence.
3. For historical and generated files, add a read-only archive/index location instead of placing them in active runbooks.
4. Retain the `special_tokens_map.json` and model-provenance limitations where model cards are indexed.
5. Resolve path conflicts by exact path and hash before any future operation.
