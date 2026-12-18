# MASTER 8B + 4B DATASET AUDIT AND RESOLUTION

**Audit date:** 2026-12-11

**Scope:** read-only inspection of the active InsightOS 2 repository and the external 8B/4B dataset packages. No training, dataset edit, application-code edit, training-config edit, model-weight download, deployment, approval, or Git mutation was performed.

## Executive summary

| Model | Overall status | Principal finding |
|---|---|---|
| Qwen3 8B Orchestrator | **BLOCKED** | 2,175 assistant turns fail the current `SlimOrchestratorTurn` contract; tool names/arguments and execution evidence are absent. |
| Qwen3 4B Analytics | **BLOCKED** | 300 lift examples are internally inconsistent; 150 schema-EDA examples contain unsupported numeric skewness estimates; 45 source fixtures are absent. |

The two datasets should not be treated as a single schema. The 8B dataset is a proposed interchange/planning envelope, while the 4B dataset is a free-form analytical explanation dataset. A backend adapter can bridge format differences, but it cannot invent tool arguments, execution evidence, or source-row provenance.

## Previous audit recovery

Both previous consolidation reports were read completely:

- `consolidation/INSIGHTOS2_TRAINING_READINESS_AUDIT.md` — historical repository dataset/training readiness audit.
- `consolidation/INSIGHTOS_2_INITIAL_TRAINING_READINESS_AUDIT.md` — current external 8B/4B/0.6B initial audit.
- `consolidation/INSIGHTOS_2_INITIAL_TRAINING_READINESS_RESULTS.json` — machine-readable prior evidence.

The older report inspected historical repository datasets and is not substituted for evidence from the external 8B/4B packages. The current external-package findings were independently rechecked.

## Project architecture

- FastAPI/SQLAlchemy backend: `backend/app/main.py`, `backend/app/agent/api.py`.
- Current orchestrator: `backend/app/agent/runtime.py`, `backend/app/agent/slim_orchestrator.py`.
- Current specialist graph: `backend/app/agent/langgraph_orchestrator.py`.
- Specialist typed contracts: `backend/app/agent/specialist_agents.py`.
- Tool registry and argument schemas: `backend/app/agent/tools.py`.
- Role model routing: `backend/app/agent/model_router.py`, `backend/app/agent/model_registry.py`.
- Ollama inference: `backend/app/agent/providers.py`.
- Current 8B runtime contract: `SlimOrchestratorTurn` with `decision`, `intent`, `plan`, `tool_calls`, `handoff_request`, `response`, `clarification_questions`.
- Current analytics specialist contract: `AnalyticsAssessment`/`AnalyticsDecision`; it approves an exact engine tool and arguments, rather than producing the 4B dataset's free-form analytical explanation.

### Training configuration and Kaggle readiness

- 8B current `backend/training/qwen3-8b/training-config.json`: `Qwen/Qwen3-8B`, revision null, sequence 512, load-in-4bit false, preparation-only, and dataset path is historical v2—not the external V2 package.
- 8B Kaggle config: `Qwen/Qwen3-8B`, revision `b968826d9c46dd6066d109eabc6255188de91218`, sequence 1024, NF4/double quant, and historical release-v3 dataset path.
- 4B external manifest: `Qwen/Qwen3-4B-Instruct`; exact repository identity remains unresolved.
- 4B Kaggle config: `Qwen/Qwen3-4B`, revision `1cfa9a7208912126459214e8b04321603b3df60c`, sequence 2048, NF4/double quant, reference-EDA v3 dataset path.
- 4B reference config uses the same base/revision and sequence 2048.
- Adapter export is `trainer.save_model(adapter_dir)` plus `tokenizer.save_pretrained(adapter_dir)`; merge/conversion is separate and not automatic.

No Kaggle GPU/OOM/CUDA compatibility test was performed.

### Verification evidence

- Relevant current backend contract tests: **167 passed**, 43 subtests passed, 2 deprecation warnings.
- Historical `backend/training/reference_eda/tests/test_pipeline.py` has one pre-existing failure: `test_checked_in_splits_validate_against_tool_registry_and_source` reports that dataset_v1 differs from the generated source blueprint. This is unrelated to the external 8B/4B packages and was not modified.

## 8B Orchestrator findings

### Structural integrity

- Records: **1,800** — train 1,440, validation 180, held-out 180.
- Assistant turns: **2,175** — 1,515 single-turn, 195 two-turn, 90 three-turn records.
- JSON parse errors: **0**.
- Role-sequence errors: **0**.
- Duplicate record IDs: **0**.
- Exact cross-split record/group/family/user-prompt overlap: **0**.
- Workflow dependency graph errors: **0**.
- 450 empty `ordered_steps` cases are intentional clarification/refusal/no-plan cases.
- 150 non-empty steps with `target_specialist=null` and `handoff_state=not_applicable` are pending-clarification cases, not a completed route.
- 19 full-first-user-message Jaccard pairs remain flagged by the review manifest.

### Runtime compatibility

Direct Pydantic validation against `SlimOrchestratorTurn` rejected **2,175/2,175** assistant turns.

Every dataset turn contains proposed fields such as `schema_version`, `objective`, `ordered_steps`, `clarification`, `routing_handoff`, `execution_state`, and `user_response`, while the current runtime requires `decision`, `plan`, `tool_calls`, `handoff_request`, `response`, and `clarification_questions`.

Classification:

- **BACKEND INTEGRATION CHANGE POSSIBLE** — shape translation for intent, plan prose, clarification, response, and routing proposal.
- **DATASET CORRECTION REQUIRED** — executable tool names/arguments are absent; the adapter cannot safely invent them.
- **DATASET CORRECTION REQUIRED** — execution-state claims are not tied to backend execution evidence.
- **NEEDS INVESTIGATION** — failure recovery is narrative only; no retry identity/state is represented.

### Tool and execution semantics

- Every assistant turn lacks an executable `tool_calls` field.
- Every assistant turn lacks a tool-result relationship.
- Current registered tools include: `list_projects;list_datasets;list_files;recommend_multi_dataset_joins;analyze_multiple_datasets;generate_evidence_report;generate_eda_evidence_report;get_profile;get_quality_report;get_inspection_handoff;get_eda_result;normalize_file;run_quality_analysis;run_eda_analysis;run_monthly_forecast;list_eda_results;list_schema_analyses;get_schema_analysis`.
- The dataset's `ordered_steps` contain free-text actions, not registered tool names and arguments.
- The current runtime distinguishes proposed tools from actual execution and replaces pending prose with runtime-generated status.
- The 8B dataset's `execution_state.completed_actions` cannot be proven against supplied execution results.

The smallest safe integration layer is therefore an adapter that translates the proposed envelope, validates tool proposals, and rejects any model claim of completed execution unless backend evidence exists.

## 4B Analytics findings

### Structural integrity

- Records: **900** — train 720, validation 90, held-out 90.
- 45 table IDs: train 36, validation 5, held-out 4.
- JSON parse errors: **0**.
- Role-sequence errors: **0**.
- Duplicate user prompts: **0**.
- Cross-split table overlap: **0**.
- Review-manifest sequence mapping to JSONL rows: **verified**.
- Per-example stable IDs are not present in the JSONL rows; they exist only in the review manifest.

### 300 lift examples

All 300 examples were independently recomputed using the standard relative-change definition:

- Treatment: `(treatment_mean - control_mean) / control_mean * 100`.
- Segment: `(Segment A median - Segment B median) / Segment B median * 100`.

All 300 stated percentages differ from the independently calculated one-decimal result. This is a genuine dataset defect, not an audit interpretation error.

The full 300-record correction manifest is:

`consolidation/master_8b_4b_resolution/4B_LIFT_CORRECTION_MANIFEST.csv`

### Unsupported skewness estimates

150 schema-EDA examples contain an assistant estimate such as `positive skew ($\approx 0.38$)`, but the prompt supplies mean, median, std, and IQR only. The prompt does not supply skewness. These numeric estimates are unsupported by embedded evidence.

### Source fixture status

The 45 source fixtures are **not recoverable** from:

- `C:\Users\NITHIN\Desktop\Insightos Datasets\4b`
- `C:\Users\NITHIN\Desktop\Insightos Datasets.zip`
- the active repository's `backend/training/reference_eda/dataset_v3/synthetic_fixtures.json`
- repository/dataset ZIP entries inspected by the audit

The 45 named source fixtures are therefore missing. Embedded prompt values can be checked arithmetically, but underlying source-row provenance cannot be verified.

## Cross-model contract

The proposed canonical contract preserves separate model responsibilities:

1. 8B identifies intent and produces a bounded plan/handoff/tool proposal.
2. Backend validates scope, dataset/file identifiers, source fingerprint, tool name, and arguments.
3. Backend executes deterministic operations and returns a trusted result with status, references, warnings, and error code.
4. 4B receives deterministic result context and evidence references, not raw source data.
5. 4B explains only supplied result claims and identifies unsupported/missing evidence.
6. 8B communicates the verified outcome to the user.

The complete proposed contract is in `CROSS_MODEL_INTEGRATION_CONTRACT.md`.

## Minimal remediation

### 8B

- Preserve the proposed interchange schema as an optional adapter input if that is the intended training target.
- Add a backend adapter for shape translation.
- Do not infer tool names or arguments.
- Require explicit tool name/args in any corrected training contract.
- Generate execution status only from backend evidence.
- Keep multi-turn conversation structure.
- Human-review routing, handoff, and failure-recovery examples.

### 4B

- Correct all 300 lift values only after explicit approval.
- Remove or source-ground all 150 unsupported numeric skewness estimates.
- Recover the 45 CSV fixtures before source-level verification.
- Preserve valid examples.
- Use a deterministic result-normalization/context-adaptation layer for backend-provided analytics results.
- Add structured claim/evidence validation to prevent unsupported numerical claims.

## Training readiness

| Model | Overall |
|---|---|
| 8B | **BLOCKED** — runtime contract, tool arguments, execution evidence, and approval remain unresolved. |
| 4B | **BLOCKED** — 300 arithmetic defects, 150 unsupported claims, missing fixtures, and approval remain unresolved. |

The detailed gate matrix is in `TRAINING_READINESS_MATRIX.md`.

## Exact deliverables

- `consolidation/master_8b_4b_resolution/MASTER_8B_4B_AUDIT.md`
- `consolidation/master_8b_4b_resolution/8B_ORCHESTRATOR_ISSUE_REGISTER.csv`
- `consolidation/master_8b_4b_resolution/4B_ANALYTICS_ISSUE_REGISTER.csv`
- `consolidation/master_8b_4b_resolution/4B_LIFT_CORRECTION_MANIFEST.csv`
- `consolidation/master_8b_4b_resolution/CROSS_MODEL_INTEGRATION_CONTRACT.md`
- `consolidation/master_8b_4b_resolution/BACKEND_ADAPTER_REQUIREMENTS.md`
- `consolidation/master_8b_4b_resolution/TRAINING_READINESS_MATRIX.md`
- `consolidation/master_8b_4b_resolution/REMEDIATION_ROADMAP.md`
- `consolidation/master_8b_4b_resolution/MASTER_AUDIT_RESULTS.json`

No original dataset, backend code, training configuration, model file, Git branch, or Git metadata was modified.
