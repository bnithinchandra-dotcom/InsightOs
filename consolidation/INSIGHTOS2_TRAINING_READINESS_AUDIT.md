# InsightOS 2 Training Readiness Audit

**Audit mode:** Read-only
**Repository:** `C:\Users\NITHIN\Desktop\InsightOs2`
**Audit date:** 2026-12-10

## 1. Executive summary

**Overall readiness: NOT READY**

No planned model is ready to start QLoRA fine-tuning.

| Model | Current readiness | Primary blocker |
|---|---|---|
| Qwen3 8B Orchestrator | NOT READY | Draft-only 24-record orchestration SFT dataset, zero approved records, baseline execution incomplete, Kaggle QLoRA compatibility unverified |
| Qwen3 4B Instruct Analytics | NOT READY | v3 reference-EDA dataset has zero approved records; dataset-level owner provenance is not record-level approval; host environment has no CUDA/QLoRA dependencies |
| Qwen3 0.6B Presentation | NOT READY | No approved visualization export or approved task-specific 0.6B split; final pipeline is blocked; current host is not a Linux/CUDA training environment |

The repository has:

- structurally valid draft datasets;
- pinned model revisions in reference-EDA configurations;
- a review-gated training script;
- PEFT/QLoRA loading and evaluation code;
- historical smoke/adaptation artifacts;
- an Ollama runtime with base models.

It does not have:

- explicit record-level human approvals;
- an approved-only dataset snapshot;
- verified Kaggle GPU/runtime compatibility;
- a completed baseline-independent evaluation for all roles;
- a verified PEFT merge/export/adapter deployment path;
- an actual completed production training run.

No historical adapter or Ollama tag is promoted to production by this audit.

## 2. Repository paths inspected

Primary evidence locations:

- `backend/training/reference_eda/`
- `backend/training/reference_eda/configs/qwen3-0.6b.json`
- `backend/training/reference_eda/configs/qwen3-4b.json`
- `backend/training/reference_eda/configs/qwen3-8b.json`
- `backend/training/reference_eda/dataset_v1/`
- `backend/training/reference_eda/dataset_v2/`
- `backend/training/reference_eda/dataset_v3/`
- `backend/training/reference_eda/train_lora.py`
- `backend/training/reference_eda/evaluate_adapter.py`
- `backend/training/reference_eda/requirements-training.txt`
- `backend/training/reference_eda/validate_dataset.py`
- `backend/training/reference_eda/review_workflow.py`
- `backend/training/qwen3-8b/insightos-agent-sft-v1.jsonl`
- `backend/training/qwen3-8b/insightos-agent-sft-v2.jsonl`
- `backend/training/qwen3-8b/releases/insightos-agent-sft-v3/`
- `backend/training/qwen3-8b/training-config.json`
- `backend/training/milestone4/qwen3_4b_dataset_report_v3.json`
- `backend/training/milestone4/qwen3_8b_dataset_report.json`
- `backend/training/milestone4/kaggle_configs/qwen3-4b-kaggle-qlora-v1.json`
- `backend/training/milestone4/kaggle_configs/qwen3-8b-kaggle-qlora-v1.json`
- `backend/training/milestone5/training-readiness-assessment-v5.json`
- `backend/training/milestone5/qwen3-8b-orchestration-benchmark-v4.json`
- `backend/training/finetuning/`
- `backend/training/finetuning/visualization/corpus/`
- `backend/training/finetuning/docs/qwen3_0_6b_final/README.md`
- `backend/app/agent/providers.py`
- `backend/app/agent/model_registry.py`
- `backend/app/agent/model_router.py`

Read-only checks performed:

- JSON/JSONL parsing and schema inventories.
- Split, category and duplicate analysis in memory.
- Three actual model-preflight commands.
- No `--train`, evaluation `--evaluate`, download or package-install command was executed.

## 3. Dataset readiness

### 3.1 Dataset existence and intended role

| Model/role | Intended dataset evidence | Dataset exists | Structural status | Human review | Explicit training approval |
|---|---|---|---|---|---|
| 8B Orchestrator | Dedicated orchestration SFT v3: `backend/training/qwen3-8b/releases/insightos-agent-sft-v3/insightos-agent-sft-v3.jsonl`; release manifest at the same directory | Yes | 24 JSON records; 24 unique IDs; release manifest records 13 train, 5 validation, 6 test | Pending | Zero; `training_authorized=false` |
| 4B Instruct Analytics | Reference EDA v3: `backend/training/reference_eda/dataset_v3/`; config `configs/qwen3-4b.json` | Yes | 250 JSON records; 150 train, 50 validation, 50 held-out; release manifest validated; no malformed lines | Draft record-level review pending | Zero; report `authorized=false` |
| 0.6B Presentation | No approved presentation-only export exists. The separate visualization corpus exists under `backend/training/finetuning/visualization/corpus/`; the reference-EDA v3 is also configured for the 0.6B base config | Exists as development assets | Visualization corpus is 12 train, 6 validation, 6 evaluation records; no approved export | Pending/not approved | Zero; pipeline explicitly reports 0 approved training/evaluation records |

### 3.2 Reference EDA v3

Verified facts:

- `dataset_report.json` records:
  - 250 examples.
  - 150 train.
  - 50 validation.
  - 50 held-out/test.
  - 40 evaluation cases.
  - 250 draft examples.
  - 0 approved examples.
  - `training_ready=false`.
- `review_manifest.json` records `fine_tuning_run_authorized=false`, `human_record_approval_count=0`, and `record_level_review_pending`.
- Read-only JSONL parsing found:
  - 150 train records, 50 validation records, 50 held-out records.
  - No malformed JSON lines.
  - 150/50/50 unique IDs within and across the three splits.
  - Required keys `id`, `category`, `messages`, `tools`, `scenario_group`, `source`, `reviewer_notes`, `validation_status`, `split`, and `license` are consistently present.
  - No exact duplicate IDs.
  - The preflight validation reports `leaking_groups=[]`.
- Independent in-memory character-trigram analysis found no exact duplicate pairs and no cross-split near-duplicate pair at a 0.88 threshold.
- The independent all-pair threshold test found 1056 high-similarity pairs within the entire v3 corpus. This is consistent with repeated prompt/target templates and does not prove cross-split leakage. The official report separately records 959 near-duplicate pairs and `cross_split_near_duplicate_pairs=0`; the methods differ but both distinguish within-corpus similarity from cross-split leakage.
- All 250 records are marked synthetic by their source/license fields.
- The 4B dataset report records owner-reported dataset-level validation, explicitly noting that no per-example approvals were created.

Task categories in v3:

- `schema_interpretation`
- `business_reasoning`
- `tool_selection`
- `structured_output`

The dataset is relevant to 4B analytics and general EDA behavior. The 8B orchestrator role also overlaps tool and structured-output categories, but the dedicated 24-record 8B orchestration set is the stronger role-specific evidence.

### 3.3 8B orchestration dataset

Verified facts:

- `insightos-agent-sft-v2.jsonl`: 24 records, 24 unique IDs.
- `insightos-agent-sft-v3.jsonl`: 24 records, 24 unique IDs.
- Release manifest:
  - train 13
  - validation 5
  - test 6
  - `human_approved_training_examples=0`
  - `training_authorized=false`
- Read-only parsing found no malformed records.
- Independent release-v3 duplicate analysis found no exact or cross-split near duplicates.
- The 24 records cover tool selection, business reasoning, structured output, grounding safety and schema interpretation.
- `training-readiness-assessment-v5.json` explicitly says:
  - baseline execution not completed;
  - baseline results not imported;
  - Kaggle compatibility not verified;
  - training authorization false.

### 3.4 0.6B visualization dataset

Verified facts:

- Development corpus: 12 train, 6 validation, 6 evaluation; 24 unique IDs.
- `backend/training/finetuning/visualization/ARCHITECTURE.md` says the D1 corpus is development-only and must not be converted into approval automatically.
- `backend/training/finetuning/docs/qwen3_0_6b_final/README.md` says the current status is `TRAINING_NOT_STARTED_APPROVAL_REQUIRED`.
- The 0.6B pipeline reports approved training, validation and evaluation counts of zero.
- The visualization governance CLI and tests reject zero-approved exports.
- No explicit 0.6B approved export is present in the inspected active workspace.

### 3.5 Dataset approval verdict

There is no explicit human approval for any of the planned models.

- **Dataset exists:** yes.
- **Structural validation:** yes for v3 and the dedicated 8B v3 release.
- **Human review:** not complete.
- **Explicit training approval:** no.

Incorrect or unsupported expected answers cannot be certified as absent. The source suite contains synthetic fixtures and draft evaluation cases, while final correctness and hallucination resistance require record-level human review.

## 4. Model and QLoRA configuration comparison

| Setting | 0.6B | 4B | 8B |
|---|---|---|---|
| Config | `configs/qwen3-0.6b.json` | `configs/qwen3-4b.json` | `configs/qwen3-8b.json` |
| Model ID | `Qwen/Qwen3-0.6B` | `Qwen/Qwen3-4B` | `Qwen/Qwen3-8B` |
| Immutable revision | `c1899de289a04d12100db370d81485cdf75e47ca` | `1cfa9a7208912126459214e8b04321603b3df60c` | `b968826d9c46dd6066d109eabc6255188de91218` |
| Dataset version | `insightos-reference-eda-v3` | `insightos-reference-eda-v3` | `insightos-reference-eda-v3` |
| Platform | Linux x86_64 CUDA | Linux x86_64 CUDA | Linux x86_64 CUDA |
| Minimum VRAM gate | 8 GiB | 24 GiB | 32 GiB |
| Quantization | NF4, 4-bit, double quant | NF4, 4-bit, double quant | NF4, 4-bit, double quant |
| Compute dtype | `auto` | `auto` | `auto` |
| LoRA rank/alpha/dropout | 8 / 16 / 0.05 | 8 / 16 / 0.05 | 8 / 16 / 0.05 |
| Target modules | q, k, v, o, gate, up, down projections | Same | Same |
| Batch size | 1 train/eval | 1 train/eval | 1 train/eval |
| Gradient accumulation | 8 | 8 | 8 |
| Sequence length | 2048 | 2048 | 2048 |
| Learning rate | 0.00002 | 0.00002 | 0.00002 |
| Epochs | 1 | 1 | 1 |
| Warm-up ratio | 0.03 | 0.03 | 0.03 |
| Weight decay | 0.01 | 0.01 | 0.01 |
| Gradient checkpointing | true | true | true |
| Save/evaluate | Epoch/epoch | Epoch/epoch | Epoch/epoch |
| Seed/data seed | 20260616 | 20260616 | 20260616 |
| Assistant-only loss | true | true | true |
| External reporting | false | false | false |
| Output path | `backend/artifacts/reference-eda-qwen3-0.6b` | `backend/artifacts/reference-eda-qwen3-4b` | `backend/artifacts/reference-eda-qwen3-8b` |

Additional configuration findings:

- Tokenizer repository/revision is not stored separately. `train_lora.py` loads tokenizer and model with `config["model_id"]` and `config["revision"]`.
- BF16/FP16 is selected at runtime from `torch.cuda.is_bf16_supported()`; no fixed BF16/FP16 compatibility is pinned in the configuration.
- The scheduler type is not explicit in JSON. `TrainingArguments` receives warm-up ratio and uses its framework default scheduler behavior.
- Optimizer is explicitly paged AdamW 8-bit in `train_lora.py`.
- The 8B separate `backend/training/qwen3-8b/training-config.json` is preparation-only, sets `base_model_revision=null`, requires a revision before run, and is not the approved reference-EDA training config.
- Kaggle 8B and 4B preparation configurations use `float16`, while reference-EDA configs use runtime `auto` dtype. They are not identical run specifications.

## 5. Training infrastructure findings

`train_lora.py`:

- supports all three model keys in the CLI choices.
- validates immutable 40-character revisions.
- pins Linux/CUDA, bitsandbytes backend and external-reporting settings.
- validates the dataset directory and release manifest.
- requires record-level approval and held-out review for actual training.
- loads pinned model and tokenizer revisions.
- enables 4-bit NF4/double quantization.
- applies LoRA rank/alpha/dropout/target modules.
- builds assistant-only completion label masks.
- uses gradient checkpointing and paged AdamW 8-bit.
- saves adapter, tokenizer and run/metrics manifests.
- writes output and failure manifests from `run_training`; preflight only is read-only.

Potential or confirmed gaps:

- The host training preflight is blocked: Python 3.14.3, Windows AMD64, no CUDA, missing PEFT/bitsandbytes/transformers/accelerate and wrong torch version.
- `cli.py` `DATASET_DIR` is fixed to `dataset_v1` for `dataset-preflight` and `dry-run`, while all three current configs point to `dataset_v3`. This can validate a stale or mismatched corpus if those CLI paths are used.
- `evaluate_adapter.py` requires preflight readiness and calls `PeftModel.from_pretrained(...)`; it can write an evaluation report when `--evaluate` is used.
- The evaluator is text-only and the README states held-out tool execution is not simulated.
- The script has no completed artifact/evaluation manifest for this repository state.
- Package pins require CUDA-matched PyTorch and Linux; the host is not compatible.

`evaluate_adapter.py` supports all three model choices, but it uses each config's pinned revision and 4-bit Peft loading.

## 6. Kaggle feasibility

Verified:

- Reference configs declare 8/24/32 GiB minimum VRAM.
- 8B Kaggle config uses one device batch, sequence 1024, rank 8, gradient accumulation 8 and NF4 double quantization.
- 4B Kaggle config uses one batch, sequence 2048, rank 8 and double NF4.
- Kaggle configs require runtime capture of Python, Torch, Transformers, Accelerate, bitsandbytes, PEFT, TRL, CUDA and GPU memory.
- Kaggle QLoRA compatibility status is explicitly unverified.

Estimated requirements, not measured facts:

| Model | Conservative estimated VRAM band | Config VRAM gate | Likely fallback |
|---|---|---:|---|
| 0.6B | 8-12 GiB for bounded QLoRA, higher uncertainty | 8 GiB | reduce sequence or rank only after benchmark evidence |
| 4B | 24-32 GiB | 24 GiB | reduce sequence length/batch already 1, reduce rank; do not alter data or target modules silently |
| 8B | 32-48 GiB | 32 GiB | reduce sequence length, rank or gradient state; Kaggle 8B config currently uses 1024 |

Not verified:

- actual Kaggle GPU model;
- VRAM;
- CUDA version;
- PyTorch/CUDA compatibility;
- bitsandbytes binary;
- tokenizer snapshot completeness;
- model download/cache availability.

No Kaggle session was started.

## 7. Evaluation readiness

### 8B Orchestrator

Available:

- 24-record orchestration SFT dataset.
- 12-case `qwen3-8b-orchestration-benchmark-v4.json`.
- Categories cover intent, planning, tool selection, handoff, output validity, error/retry and unsupported claims.
- Human semantic review is required.
- Historical baseline reports exist but are not a completed independent base-model run.

Gaps:

- benchmark and training datasets remain draft-only;
- baseline execution/import incomplete;
- tool execution is proposal-only in the benchmark;
- no immutable baseline report tied to an exact run is established;
- no completed before/after fine-tuning comparison.

### 4B Analytics

Available:

- 250 reference-EDA examples.
- 40 held-out human-review cases.
- category coverage for schema, business reasoning and structured output.
- synthetic fixture validation and SQL/Python/DAX checks.

Gaps:

- all records remain draft;
- no explicit record-level analytics approval;
- no workflow-aware tool execution runner for held-out tool cases;
- no independent 4B baseline evaluation;
- no actual statistical, EDA or chart acceptance threshold was approved.

### 0.6B Presentation

Available:

- visualization registry and schema;
- chart-selection and structured-specification corpus;
- 12 train, 6 validation and 6 evaluation examples;
- deterministic registry-aware validator and tests.

Gaps:

- no approved export;
- no independent 0.6B baseline/evaluation;
- no deployed chart/layout benchmark;
- no approved KPI/reference fidelity threshold;
- no completed dashboard-layout acceptance suite.

Cross-model gaps:

- no single baseline comparison artifact links all three models;
- no accepted numerical pass thresholds;
- no completed workflow-aware tool execution runner;
- no completed leakage correction after record-level approval;
- no reproducible environment proof for the pinned package versions.

## 8. PEFT deployment architecture comparison

### Option A — Merge/export adapters for Ollama

Advantages:

- preserves the existing Ollama provider and model-switch/lifecycle abstraction;
- adapter use is converted to deployable model artifacts;
- no PEFT runtime lifecycle inside FastAPI;
- fits the repository's Ollama-only provider decision.

Requirements:

- merge or export each PEFT adapter against the exact pinned base model;
- preserve exact base revision and tokenizer revision;
- produce and pin a model artifact digest;
- verify GGUF conversion toolchain and chat template;
- benchmark structured output and tool selection;
- add an immutable model registry entry for the converted tag;
- verify all three model sizes and fallback behavior.

Unknowns:

- whether the current 4B/8B/0.6B configurations can all be converted successfully;
- quantized merge quality;
- GGUF conversion availability and exact chat-template compatibility;
- memory and latency after conversion.

No merge, GGUF or export implementation was found in the repository.

### Option B — Dedicated Transformers + PEFT runtime

Advantages:

- can load base and PEFT adapter directly;
- preserves adapter weights and provenance more directly;
- allows 4-bit PEFT configuration to remain explicit.

Costs and risks:

- FastAPI/provider lifecycle must gain Transformers loading;
- GPU/CPU memory, unload and concurrency become application concerns;
- tokenizer/model loading is coupled to application runtime;
- process startup and container resource requirements become more complex;
- the current provider abstraction, Docker environment and tests do not implement this runtime.

### Recommendation

**Option A, merge/export adapters for Ollama, is the preferred target architecture**, because the application already uses Ollama and the model lifecycle contract is Ollama-oriented.

It is not ready to implement until each trained adapter, base revision and conversion result has an immutable provenance chain.

## 9. Historical artifact classification

| Artifact | Classification |
|---|---|
| Synthetic 0.6B PEFT adapter in primary/preservation | Historical experiment / smoke test / unverified checkpoint |
| 0.6B synthetic adapter manifest | Smoke-test evidence; explicitly `production_ready=false` |
| 0.6B adapter README/model card | Incomplete model provenance; not a production card |
| Base Hugging Face 0.6B weight | Historical preserved base/model weight; not proof of adapter derivation |
| 8B Ollama tags and custom `insightos-qwen3-8b:latest` | Runtime artifact; tag/digest does not prove Hugging Face or fine-tuned provenance |
| 4B/8B Kaggle configs | Preparation-only candidate configurations |
| 8B orchestration SFT v1/v2/v3 | Draft synthetic datasets; v3 release not approved |
| Reference EDA v1/v2/v3 | Draft synthetic datasets; v3 release structurally validated and not approved |
| 0.6B visualization development corpus | Development-only candidate data; not approved |
| Training/evaluation reports | Historical evidence or pending baseline/evaluation; not production approval |

No historical checkpoint is classified as production-ready or approved training artifact.

## 10. Blockers and risks

1. Zero approved examples for all three intended roles.
2. No approved-only dataset snapshot.
3. No record-level qualified human review.
4. Host is Windows/Python 3.14/no CUDA; not the configured training platform.
5. Required training dependencies are absent or mismatched.
6. Kaggle GPU compatibility and VRAM are unverified.
7. 8B independent baseline execution remains incomplete.
8. 4B and 0.6B live baseline/evaluation is incomplete.
9. No verified PEFT merge, GGUF conversion or Ollama deployment pipeline.
10. The 0.6B final visualization pipeline is explicitly blocked pending approval and complete targets.
11. The separate 8B preparation config has a null immutable base revision and is not the same as the reference-EDA 8B config.
12. 8B/4B training configs use different sequence lengths from the Kaggle 8B preparation config; run manifests must resolve the intended specification.
13. The CLI's `dry-run` and `dataset-preflight` fixed v1 dataset path is inconsistent with all three current configs pointing to v3.

## 11. Exact prerequisites before training

1. Complete record-level human approval for the actual split and evaluation suite.
2. Generate and hash a complete approved-only snapshot.
3. Confirm no split, scenario or semantic leakage remains.
4. Run and archive an independent base-model benchmark for 8B, 4B and 0.6B.
5. Confirm each model's immutable revision and exact tokenizer snapshot.
6. Provision a Linux x86_64 CUDA environment with Python 3.10-3.12.
7. Install exact pinned PyTorch/CUDA/bitsandbytes/PEFT/Transformers/TRL/Accelerate versions or update all version evidence consistently.
8. Verify CUDA, GPU name and VRAM in the actual environment.
9. Resolve the v1/v3 CLI path mismatch.
10. Decide and document the final 8B, 4B and 0.6B dataset specifications.
11. Approve role-specific evaluation suites and pass criteria.
12. Implement or separately verify adapter merge/export, GGUF conversion and Ollama registration.
13. Preserve run manifests linking base revision, tokenizer revision, dataset hashes, training parameters, adapter hash, evaluation report and reviewer approvals.

## 12. Recommended training sequence

No training should start until the prerequisites are complete.

The safest planned order remains:

1. Qwen3 8B Orchestrator.
2. Qwen3 4B Instruct Analytics.
3. Qwen3 0.6B Presentation.

Before 8B training:

- baseline 8B and run the orchestration benchmark.
- approve the dedicated 24-record v3 orchestration dataset or replace it with a larger approved role-specific dataset.
- verify the final training config and Kaggle runtime.

Before 4B training:

- decide whether reference-EDA v3 or a dedicated 4B analytics/EDA dataset is authoritative.
- complete record-level approvals and independent 4B baseline.

Before 0.6B training:

- complete the 0.6B visualization review/export pipeline.
- independently evaluate chart selection and structured visualization specs.
- confirm task-specific targets and a complete approved train/validation/evaluation export.

## 13. Final readiness verdict

**Overall: NOT READY**

### Per-model verdict

- Qwen3 8B: **NOT READY**
- Qwen3 4B: **NOT READY**
- Qwen3 0.6B: **NOT READY**

### Per-area verdict

- Dataset existence: **READY WITH CONDITIONS** only in the sense that draft datasets exist; the approval stage is not ready.
- Structural dataset validation: **READY WITH CONDITIONS**.
- Human and explicit approval: **NOT READY**.
- Host training environment: **NOT READY**.
- Kaggle feasibility: **NOT VERIFIED**.
- Evaluation readiness: **NOT READY**.
- PEFT deployment: **NOT VERIFIED**.

No training should be initiated after this audit. The next action is to complete a human approval and baseline/evaluation plan, not to modify or run the training scripts.
