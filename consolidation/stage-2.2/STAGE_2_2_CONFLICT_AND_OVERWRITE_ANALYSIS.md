# Stage 2.2 Conflict and Overwrite Analysis

## Active target conflicts

| Candidate | Target path | Existing target file? | Conflict disposition |
|---|---|---|---|
| Root-cause and implementation plan | `docs/INSIGHTOS_END_TO_END_ROOT_CAUSE_AND_IMPLEMENTATION_PLAN.md` | No | No same-path conflict; recovery remains approval-gated |
| Workflow acceptance report | `docs/INSIGHTOS_END_TO_END_WORKFLOW_ACCEPTANCE_REPORT.md` | No | No same-path conflict; historical recovery only |
| Correction history | `data/data2/correction_history.jsonl` | No | No same-path conflict; organization and provenance review required |
| 20 remaining Markdown files | Their exact primary-relative paths | No for the reconciled 22-item set | No overwrite now; they remain preservation evidence |
| Primary `dataset_v1` variants | Existing target acceptance/target variants | Yes, for the three target paths | Preserve both variants; do not replace the target variant |
| Acceptance `dataset_v1` variants | Existing target paths | Yes | Target already matches acceptance variants |

## Overwrite controls

- No future operation should use `Copy-Item -Force`, equivalent overwrite behavior, or replacement logic without an exact destination check.
- Destination existence must be compared before every operation.
- If a future destination exists, stop and produce a diff/hash review; never infer authority from file size or timestamp.
- Preserve source and destination hashes before and after any separately approved operation.
- For `dataset_v1`, no variant becomes authoritative without an owner and provenance decision.
- For correction history, no duplicate copy should be placed into active data unless the organization owner approves it.

## Existing organization conflicts

- The 22 primary-only Markdown files have no active target path. They are not conflicts with existing target files, but many may have historical or version-specific status.
- The correction-history file is ignored/primary-only and lacks a declared active target data contract.
- Primary and acceptance/target `dataset_v1` records have identical IDs/content, but byte hashes differ. A future canonicalization operation would need explicit serialization rules.
- Base model and adapter names differ: full Hugging Face base versus Unsloth 4-bit base. This is not an overwrite conflict but a provenance conflict.
- Ollama tags must not be used to identify, replace or merge Hugging Face checkpoints.
