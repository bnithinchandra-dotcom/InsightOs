# Semantic Duplicate Report

## Scope and method

Compared 149 distinct relative-path/content-hash document versions
across the independently inventoried primary, acceptance, and target worktrees.
Identical copies of the same relative path across worktrees are collapsed for
similarity scoring. Exact duplicate content at different paths is reported
separately. Similarity uses normalized term-frequency/inverse-document-frequency
cosine scores; a score is a review signal, not proof of duplication.

## Exact duplicate content at different paths

| Relative path | SHA-256 | Number of paths |
|---|---|---:|
| `backend/training/milestone5/qwen3-8b-baseline-human-validation-v1.md` | `2c51ae5bc9b9286eb82e1574f560e82df24128517b3623a905dcc00bcbb81c90` | 2 |
| `data/qwen3-8b-baseline-human-validation-v1.md` | `2c51ae5bc9b9286eb82e1574f560e82df24128517b3623a905dcc00bcbb81c90` | 2 |
| `backend/training/milestone5/README.md` | `b564b1ce2367421278569cee57a326d0ed81d76068f87feadb59d8dbba731990` | 2 |
| `data/insightos-qwen3-8b-baseline-kaggle-handoff-v5/README.md` | `b564b1ce2367421278569cee57a326d0ed81d76068f87feadb59d8dbba731990` | 2 |

## Similarity candidates (score >= 0.65)

| Score | Document A | Document B | Assessment |
|---:|---|---|---|
| 1.000 | `backend/training/milestone5/README_v2_5_0.md` | `data/README_v2_5_0.md` | Review signal only; not evidence of duplicate content. |
| 1.000 | `backend/training/milestone5/Runtime_Evaluation_Report_v2_5_0.md` | `data/Runtime_Evaluation_Report_v2_5_0.md` | Review signal only; not evidence of duplicate content. |
| 0.920 | `backend/artifacts/evaluation-results/qwen3-live-benchmark/20261103T150814Z-4dbb2f43/benchmark_summary.md` | `backend/artifacts/evaluation-results/qwen3-live-benchmark/20261103T150934Z-bb2c833f/benchmark_summary.md` | Review signal only; not evidence of duplicate content. |
| 0.855 | `docs/architecture/system-design.md` | `README.md` | Review signal only; not evidence of duplicate content. |
| 0.850 | `consolidation/stage-1/acceptance_git_state.md` | `consolidation/stage-1/primary_git_state.md` | Review signal only; not evidence of duplicate content. |
| 0.752 | `docs/FIRST_RESPONSE_LATENCY_OPTIMIZATION_REPORT.md` | `docs/NORMAL_AI_RESPONSE_LATENCY_REPORT.md` | Review signal only; not evidence of duplicate content. |
| 0.745 | `backend/artifacts/evaluation-results/qwen3-live-benchmark/20261103T150814Z-4dbb2f43/benchmark_summary.md` | `backend/artifacts/evaluation-results/qwen3-live-benchmark/20261103T153942Z-77e899f2/benchmark_summary.md` | Review signal only; not evidence of duplicate content. |
| 0.743 | `docs/PHASE_3_STAGE_C2_1_AUDIT_CORRECTIONS.md` | `docs/PHASE_3_STAGE_C2_1_SECOND_INDEPENDENT_REVIEW.md` | Review signal only; not evidence of duplicate content. |
| 0.741 | `docs/PHASE_3_STAGE_C2_1_FINAL_INDEPENDENT_REVIEW.md` | `docs/PHASE_3_STAGE_C2_1_SECURITY_AND_LIFECYCLE.md` | Review signal only; not evidence of duplicate content. |
| 0.732 | `docs/PHASE_3_STAGE_C2_1_IMPLEMENTATION_REPORT.md` | `docs/PHASE_3_STAGE_C2_1_SECURITY_AND_LIFECYCLE.md` | Review signal only; not evidence of duplicate content. |
| 0.729 | `docs/PHASE_3_STAGE_C2_1_FINAL_INDEPENDENT_REVIEW.md` | `docs/PHASE_3_STAGE_C2_1_IMPLEMENTATION_REPORT.md` | Review signal only; not evidence of duplicate content. |
| 0.722 | `docs/PHASE_3_STAGE_C2_1_AUDIT_CORRECTIONS.md` | `docs/PHASE_3_STAGE_C2_1_FINAL_INDEPENDENT_REVIEW.md` | Review signal only; not evidence of duplicate content. |
| 0.717 | `docs/PHASE_3_STAGE_C2_1_FINAL_INDEPENDENT_REVIEW.md` | `docs/PHASE_3_STAGE_C2_1_SECOND_INDEPENDENT_REVIEW.md` | Review signal only; not evidence of duplicate content. |
| 0.714 | `backend/OPEN_MODEL_FOUNDATION.md` | `docs/architecture/adaptive-agent-runtime-plan.md` | Review signal only; not evidence of duplicate content. |
| 0.714 | `backend/training/evaluation/BA_DA_BENCHMARK_DEEP_AUDIT.md` | `backend/training/evaluation/BA_DA_FINAL_35_CASE_REVIEW.md` | Review signal only; not evidence of duplicate content. |
| 0.711 | `backend/OPEN_MODEL_FOUNDATION.md` | `backend/QWEN3_FINE_TUNING_PREPARATION.md` | Review signal only; not evidence of duplicate content. |
| 0.702 | `backend/CHAT_ENGINE_INTEGRATION.md` | `docs/architecture/system-design.md` | Review signal only; not evidence of duplicate content. |
| 0.700 | `backend/training/milestone5/qwen3-8b-evaluation-audit-2026-11-06.md` | `backend/training/milestone5/qwen3-8b-second-evaluation-audit-2026-11-06.md` | Review signal only; not evidence of duplicate content. |
| 0.700 | `docs/PHASE_3_STAGE_C2_1_AUDIT_CORRECTIONS.md` | `docs/PHASE_3_STAGE_C2_1_IMPLEMENTATION_REPORT.md` | Review signal only; not evidence of duplicate content. |
| 0.690 | `docs/PHASE_3_STAGE_C2_1_DEPLOYMENT_MIGRATION_ACCEPTANCE.md` | `docs/PHASE_3_STAGE_C2_1_ISSUE_1_2_RESOLUTION_REPORT.md` | Review signal only; not evidence of duplicate content. |
| 0.683 | `docs/PHASE_3_STAGE_C2_1_AUDIT_CORRECTIONS.md` | `docs/PHASE_3_STAGE_C2_1_SECURITY_AND_LIFECYCLE.md` | Review signal only; not evidence of duplicate content. |
| 0.681 | `docs/architecture/adaptive-agent-runtime-plan.md` | `README.md` | Review signal only; not evidence of duplicate content. |
| 0.681 | `docs/PHASE_3_STAGE_B_IMPLEMENTATION_REPORT.md` | `docs/PHASE_3_STAGE_C1_IMPLEMENTATION_REPORT.md` | Review signal only; not evidence of duplicate content. |
| 0.678 | `docs/INSIGHTOS_END_TO_END_ROOT_CAUSE_AND_IMPLEMENTATION_PLAN.md` | `README.md` | Review signal only; not evidence of duplicate content. |
| 0.676 | `backend/CHAT_ENGINE_INTEGRATION.md` | `README.md` | Review signal only; not evidence of duplicate content. |
| 0.672 | `backend/OPEN_MODEL_FOUNDATION.md` | `README.md` | Review signal only; not evidence of duplicate content. |
| 0.665 | `docs/INSIGHTOS_END_TO_END_ROOT_CAUSE_AND_IMPLEMENTATION_PLAN.md` | `docs/PHASE_3_CLEANING_PREPROCESSING_IMPLEMENTATION_REPORT.md` | Review signal only; not evidence of duplicate content. |
| 0.665 | `docs/PHASE_3_STAGE_C1_IMPLEMENTATION_REPORT.md` | `docs/PHASE_3_STREAMING_AND_SPECIALIST_LATENCY_REPORT.md` | Review signal only; not evidence of duplicate content. |
| 0.664 | `docs/architecture/adaptive-agent-runtime-plan.md` | `docs/architecture/system-design.md` | Review signal only; not evidence of duplicate content. |
| 0.661 | `backend/training/milestone5/README.md` | `data/InsightOS_Qwen3_8B_Runtime_Evaluation_v2_README.md` | Review signal only; not evidence of duplicate content. |
| 0.661 | `docs/PHASE_3_STAGE_C2_1_IMPLEMENTATION_REPORT.md` | `docs/PHASE_3_STAGE_C2_1_SECOND_INDEPENDENT_REVIEW.md` | Review signal only; not evidence of duplicate content. |
| 0.661 | `data/insightos-qwen3-8b-baseline-kaggle-handoff-v5/README.md` | `data/InsightOS_Qwen3_8B_Runtime_Evaluation_v2_README.md` | Review signal only; not evidence of duplicate content. |
| 0.660 | `backend/artifacts/evaluation-results/qwen3-live-benchmark/20261103T150934Z-bb2c833f/benchmark_summary.md` | `backend/artifacts/evaluation-results/qwen3-live-benchmark/20261103T153942Z-77e899f2/benchmark_summary.md` | Review signal only; not evidence of duplicate content. |
| 0.653 | `docs/PHASE_2_1_SINGLE_SOURCE_ANALYTICS_COMPLETION_REPORT.md` | `docs/PHASE_2_SINGLE_SOURCE_ANALYTICS_IMPLEMENTATION.md` | Review signal only; not evidence of duplicate content. |
| 0.650 | `docs/DASHBOARD_CHART_TYPE_EDITING_IMPLEMENTATION.md` | `docs/DASHBOARD_CROSS_DATA_CHAT_ACCEPTANCE_REPORT.md` | Review signal only; not evidence of duplicate content. |

## Disposition

No document was deleted, moved, or overwritten. Keep historical evaluation runs
and stage-specific implementation/security/test reports as distinct evidence
unless an owner confirms which version is authoritative.
