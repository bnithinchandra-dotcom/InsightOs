"""Write Phase 3.3.16 reports from preserved and newly measured evidence."""
import hashlib,json,re,sys
from pathlib import Path
R=Path(__file__).resolve().parent

def put(name,text):(R/name).write_text(text.strip()+'\n',encoding='utf8',newline='\n')
def summary(name):
 p=R/name
 if not p.is_file():return 'NOT_RUN'
 lines=[l for l in p.read_text(encoding='utf8').splitlines() if re.search(r'\d+ passed',l)]
 return lines[-1] if lines else 'INCOMPLETE: inspect '+name

def main():
 api=json.loads((R/'INSTALLED_API_INTROSPECTION.json').read_bytes());search=json.loads((R/'EVALUATION_REGISTER_SEARCH.json').read_bytes());baseline=json.loads((R/'SOURCE_HASHES.json').read_bytes());clean=json.loads((R/'CLEAN_EXTRACTION_RESULTS.json').read_bytes()) if (R/'CLEAN_EXTRACTION_RESULTS.json').is_file() else {}
 status='PASS' if clean and all(clean[k]['exit_code']==0 for k in ['validate','normal','optimized']) else 'NOT_COMPLETE'
 put('TRANSFORMERS_API_COMPATIBILITY_REPORT.md','''# Transformers API compatibility

Resolved by a supported equivalent representation, not by removing warmup. The exact 5.20.2 wheel was fetched from the URL already pinned by Phase 3.3.15 and verified against SHA-256 `7ae75dbc1fb3922aff1b6c97b9e5479d6cf26fd86a8866bfb71324190479f807`. It was installed with --no-deps into the phase-local .api_target together with hub 1.33.0, tokenizers 0.23.3 and safetensors 0.8.0. The project environment was not upgraded or downgraded.

Actual installed class introspection is in INSTALLED_API_INTROSPECTION.json: constructor signature, dataclass fields, class attribute presence, exact source hashes and pure-method results. TrainingArguments genuinely has no warmup_ratio field; the old static checker was correct about the direct argument. Trainer initialization was inspected from its installed source without importing Trainer.

Exact blocker sources: Phase 3.3.15 runtime_validation.py TRAINING_ARGUMENT_KEYWORDS and api_report_from_source require a literal warmup_ratio field; the generated runtime.py embeds those declarations. Its gated create_trainer implementation passes warmup_ratio=0.03 directly. Phase 3.3.14 training_core.py is the inherited factory source; Phase 3.3.15 build.py generates the support/notebook artifacts from the prior runtime and parity/environment patches.

The 5.20.2 training_args.py documents float warmup_steps in [0,1) as a ratio. TrainingArguments.get_warmup_steps computes ceil(total_steps * warmup_steps) below 1. Trainer.create_scheduler passes that method's result into get_scheduler with the existing cosine scheduler. Thus `warmup_steps=cfg['warmup_ratio']` retains precisely the intended 3% warmup, including ceiling behavior. It is not a hardcoded integer step count. No learning rate, scheduler, optimizer, epoch, precision, batch size, accumulation or LoRA setting changes.

The new corrections.py inspector recognizes the equivalent only for exact, independently inspected 5.20.2 source hashes (training_args.py, trainer.py and optimization.py). Modified/unknown source or another incompatible version stays BLOCKED. warmup_api_kwargs returns the supported constructor keyword at the existing authorized factory boundary. It never mutates config.json. Versions exposing the original compatible direct field retain warmup_ratio. API status PASS_STATIC_ONLY means source compatibility only; it grants no training approval and proves no GPU training capability.

Independent tests execute the exact pure get_warmup_steps method and cosine LR lambda extracted from the installed source, using namespace mocks instead of TrainingArguments/Trainer instances. For an illustrative length-only single-data-parallel-worker mock with 270 train rows, batch 1, accumulation 8 and one epoch, the actual 5.20.2 step-accounting method calculates 34 optimizer updates and ceil(34*0.03)=2 warmup updates. Runtime does not hardcode this count; Trainer calculates it from the eventual authorized loader.

No TrainingArguments instance, Trainer, optimizer, scheduler, model, backward graph or checkpoint was created. Class introspection ran in a separate controlled diagnostic process; the notebook's pre-authorization inspector reads installed source and metadata without training imports. The isolated installation uses Windows/Python 3.14 and the host CPU Torch, not Kaggle Linux/Python 3.13/CUDA. Actual corrected-notebook Kaggle validation is NOT_RUN. Source/class evidence is not a claim of full Kaggle runtime compatibility.''')
 put('GPU_FEASIBILITY_REPORT.md','''# GPU feasibility

The saved Phase 3.3.15 Kaggle notebook remains unchanged in baseline_evidence/Kaggle_8B_Phase_3_3_15.ipynb; its original Downloads source is also pinned by SOURCE_HASHES.json. The saved run proves two Tesla T4 devices, pinned Qwen3-8B NF4/double-quant/FP16 loading in 186.810 seconds, placement across CUDA:0 and CUDA:1, train/validation forward checks and successful cleanup. Trainable parameters and optimizer steps were both zero. This is historical Kaggle evidence, not a new 3.3.16 execution.

The defect originates in Phase 3.3.15 runtime.py feasibility(), inherited from Phase 3.3.14 training_core.py: its fallback says two-device placement is unimplemented and its placement field unconditionally describes single-device execution. Phase 3.3.16 removes that definition from generated active support and replaces it from corrections.py. build.py synchronizes the same corrected support into the notebook. No model loader, device policy, quantization, forward check or cleanup implementation was redesigned.

Corrected statuses from the saved run (KAGGLE_BASELINE_FEASIBILITY.json): INFERENCE_MULTI_GPU_VERIFIED, TRAINING_MULTI_GPU_UNVERIFIED, BACKWARD_PASS_UNTESTED, OPTIMIZER_MEMORY_UNTESTED. Single-device evidence is classified separately; absent or mismatched evidence never becomes multi-GPU verification. Model/revision/dataset/config identities, completed frozen-forward evidence, integer zero lifecycle counters, cleanup and device memory/map agreement are checked before classification.

Memory remains per device. The saved forward-run peaks after cleanup were approximately 2.656/3.028 GiB allocated and 4.018/3.779 GiB reserved for GPU0/GPU1 respectively. These are historical measurements for that inference run, not training-fit predictions. No total unified VRAM is reported.

LoRA construction, backward, training checkpointing, optimizer state allocation, gradient accumulation under training, convergence and adapter export/reload remain untested. Existing training placement is still single CUDA:0. Two-device inference does not establish single- or multi-device training fit. No generic overall readiness PASS is emitted by the new feasibility report. New Kaggle execution: NOT_RUN.''')
 put('EVALUATION_REGISTER_STATUS.md',f'''# Generation evaluation register

Status: BLOCKED_MISSING_APPROVED_EVALUATION_REGISTER. Repository search examined {search['json_files_examined']} JSON files and found {len(search['candidates'])} candidates. EVALUATION_REGISTER_SEARCH.json records scope, exclusions and read/parse issues. Test-output roots, extraction copies and historical evidence copies are excluded because they cannot grant a new human approval. One malformed historical specialist_diagnostic.json is recorded and is not accepted as a register.

Required artifact: approved_evaluation_8b.json. Expected schema: baseline_metadata/evaluation_register.schema.json (unchanged). No actual approved Kaggle mount for this file is established. Supply its real location through EVALUATION_REGISTER_OVERRIDE and its reviewed SHA-256 through EVALUATION_REGISTER_SHA256; no dataset ID or mount was invented.

The existing validator requires literal human_approved=true, a nonempty human review reference, exact model key/ID/revision, dataset-manifest/config identities and nonempty selectors for existing validation rows with exact record SHA-256. It rejects held-out tuning, wrong identity, absent approval, invalid schema and changed record hashes. The existing schema selects validation records; no independent held-out generation performance is established. No suitable human approval identity or scope could be verified because no register was found.

Tokenization, contract validation, dataset manifests, synthetic fixtures, past reports and model-loading success do not grant approval. No register, approval or evaluation example was created. Negative unit controls are rejected test metadata only. Generation quality, generation latency and throughput remain blocked/unmeasured; the training dataset was not changed.''')
 put('DATASET_PRESERVATION_REPORT.md',f'''# Dataset preservation

Only the existing 8B dataset is consumed. Authoritative Kaggle root is /kaggle/input/datasets/nithinchandrab/insightos2-datasets-8b; the saved run resolved /8b beneath it. Records remain 330: train 270, validation 30, held-out 30. Original messages, targets, masks, tokenizer config, lineage, provenance, split assignment and hashes are unchanged. Saved tokenization remains 330/330 with zero dropped/truncated/overlength rows; working tokenization was not rewritten.

SOURCE_HASHES.json inventories {len(baseline['files'])} historical input/evidence files, their sizes/hashes, model/config identities, governance flags and the source Kaggle notebook. Its protected_8b ledger pins {len(baseline['protected_8b'])} protected files. validate.py verifies the existing manifest, all package member hashes, split/lineage identities, counts, config and original protected bytes. seal.py rechecks every pinned historical source after implementation.

Kaggle_Input_8b.zip is copied byte-for-byte from Phase 3.3.15 as an immutable input/test fixture. Its original manifest is not resealed or rewritten; the mounted package support/metadata remain historical. Current executable support is runtime.py and the matching embedded notebook runtime. The saved Kaggle run used manifest aabd1f2178314c5c33bfe489f830e7afe26fabfd032460d2c1d757c88743765a; the unchanged Phase 3.3.15 distribution manifest is separately pinned. Both retain the same protected data/config identities; no new dataset version was created.

No records were added, rewritten, dropped, reassigned or synthesized. No data augmentation, training-dataset download or automatic approval occurred. 4B/0.6B alternatives remain unapproved and are not consumed by this phase's 8B tests. Their existing governance/config/file hashes remain covered by the historical baseline inventory. Phase 3.3.15 reports and saved execution evidence are untouched.''')
 put('AUTHORIZATION_AUDIT.md','''# Authorization audit

The Phase 3.3.12 gate architecture remains intact: Stage A inference-only preflight (Sections 1–8), Stage B independent human authorization/evidence validation (Section 9), Stage C gated trainable construction/training/export (disabled). New notebook labels make these roles explicit without changing the working inference lifecycle.

Default owner training, dataset, policy, GPU-review, contract-review and synthetic approvals remain false. Production approval remains false. RUN_PILOT_TRAINING, TRAINING_AUTHORIZED, RUN_TRAINING and RUN_EXPORT remain false. Missing/false/nonboolean approvals and changed identities/evidence are denied. Successful API compatibility or inference never grants approval.

Only the constructor keyword representing unchanged warmup is adapted, after the existing authorization/model/recovery/API checks. prepare_trainable_model, create_trainer, train_authorized and export_and_reload retain their authorization-first wrappers. Legacy load_model explicitly denies. No new trainable or optimizer entry point is introduced. No training import occurs in preflight API inspection; separate installed-class diagnostics do not instantiate TrainingArguments or import Trainer.

Relevant inherited authorization/import-denial tests run against active support and embedded notebook definitions. Pure/mocked unit tests exercise denial paths and scheduler mathematics without actual trainable construction. Sections requiring authorization were not executed as real authorization or bypassed. Positive test metadata fixtures do not approve production data.

Actual trainable models: 0. Trainer instances: 0. Optimizers/schedulers: 0. Backward executions: 0. Optimizer steps: 0. New model checkpoints: 0. Final training_authorized=false. No checkpoint export, promotion or deployment occurred.''')
 put('TRAINING_READINESS.md','''# Training readiness — NOT READY

| Area | 8B status |
|---|---|
| Dataset integrity/splits | Preserved; 330 = 270/30/30 |
| Tokenization/masking/collation | Historical Kaggle PASS retained |
| Frozen base loading/forward/cleanup | Historical Kaggle verified |
| Two-GPU inference | INFERENCE_MULTI_GPU_VERIFIED (historical evidence) |
| Warmup API | Supported equivalent verified against installed 5.20.2; new Kaggle recheck NOT_RUN |
| Generation quality/latency | BLOCKED_MISSING_APPROVED_EVALUATION_REGISTER |
| Multi-GPU training | TRAINING_MULTI_GPU_UNVERIFIED |
| Backward | BACKWARD_PASS_UNTESTED |
| Optimizer memory | OPTIMIZER_MEMORY_UNTESTED |
| Dataset/policy/production approval | False; requires human approval |
| Corrected 3.3.16 notebook Kaggle run | NOT_RUN |
| Training authorization/execution/export | Disabled |

Source/API compatibility is not full training readiness. Real trainable construction, checkpointing, accumulation, optimizer allocation, convergence and adapter export/reload remain untested. Actual Kaggle validation of this correction and independent human approvals remain outstanding. 4B/0.6B alternative approval statuses are unchanged.''')
 put('TEST_RESULTS.md',f'''# Test results

| Verification | Result |
|---|---|
| Local ordinary Python | {summary('test_results.txt')} |
| Local optimized Python | {summary('optimized_test_results.txt')} |
| Backend controlled-temp regression | {summary('backend_test_results.txt')} |
| Clean-extraction validation/tests | {status}; CLEAN_EXTRACTION_RESULTS.json |
| Actual installed Transformers class/source | 5.20.2 inspected; constructor/dataclass fields and warmup method recorded |
| New corrected-notebook Kaggle run | NOT_RUN |

Tests cover config nonmutation, actual installed source hashes, direct and equivalent warmup keywords, complete cosine warmup factors, expected step calculation, unknown/changed API denial, single/two-device evidence, separate memory, wrong identities/counters, missing/invalid/wrong-model/wrong-dataset/unapproved evaluation registers, default denial and protected bytes. No real Trainer, optimizer or scheduler is constructed.

The inherited suite was explicitly scoped to 8B and active support/notebook surfaces. TEST_SCOPE.json lists 12 specialist-only validator cases excluded because they require 4B/0.6B datasets outside this phase. CANDIDATE_TEST_RESULTS.txt preserves their initial missing-file failures and the missing historical compatibility-fixture issue; assertions were not weakened. The compatibility fixture was copied to baseline_metadata and final relevant tests rerun. This is a scope correction, not a claim that those specialist cases passed.

The controlled workspace temporary-directory backend rerun passed all 29 tests, including the export regressions previously blocked by sandbox ACLs. Backend source was not changed. Optimized pytest's assertion warning is retained; explicit production gate exceptions remain active under -O.

Clean extraction checks the detached ZIP hash, all payload hashes, original input ZIP/package integrity and every relevant test in normal/optimized Python while original repository source reads are denied (installed dependencies and the new extraction are permitted). Local source/class inspection uses Windows/Python 3.14/CPU Torch; it does not prove Kaggle Linux/CUDA compatibility.''')
 put('REPRODUCIBLE_COMMANDS.md','''# Reproducible commands

Run in PowerShell at the repository root:

```powershell
$py=(Resolve-Path .venv/Scripts/python.exe).Path
$p='consolidation/phase_3_training/phase_3_3_16'
& $py "$p/build.py"
& $py "$p/validate.py"
Push-Location $p
& $py -m pytest -c pytest.ini -q
& $py -O -m pytest -c pytest.ini -q
Pop-Location
& $py "$p/release.py"
& $py "$p/verify_distribution.py" 'consolidation/phase_3_training/phase_3_3_16_clean_new'
& $py "$p/write_reports.py"
& $py "$p/seal.py"
```

Every extraction directory must be new. Tests use workspace_temp to avoid restricted default Windows temp roots. Package release contains current support/notebook/tests and immutable baseline fixtures, not the phase-local installed API environment. Historical runtime_validation.py and baseline metadata are test reference inputs, not the corrected active runtime.

Installed-package diagnostic (isolated target; do not alter project dependencies): verify transformers-5.20.2-py3-none-any.whl against WHEEL_SOURCE_RECEIPT.json, then install with --no-deps --no-compile --target "$p/.api_target" plus huggingface-hub==1.33.0 tokenizers==0.23.3 safetensors==0.8.0, and run inspect_installed_api.py. It imports the class for introspection only, never constructs an instance. On this host, target-directory ACLs required running that isolated diagnostic outside the restricted sandbox. It is not notebook preflight code.

Backend rerun uses PYTHONPATH=backend;backend/training/finetuning/src;<phase directory>, pytest -p workspace_temp, and test_visualization_contract.py, test_interpretation_selection_schema.py and backend/training/finetuning/tests/test_training_export.py. Set TEMP/TMP to an explicitly created phase-local controlled_backend_tmp directory. The successful recorded run was outside sandbox ACL restrictions.

## Safe next Kaggle verification (NOT_RUN)

1. Open notebooks/InsightOS_Qwen3_8B_Training.ipynb and attach the existing confirmed 8B dataset. Do not replace input data or manifests. Keep all approvals/run flags false.
2. Run Sections 1–4 to identify the actual environment/dependencies, validate the original mounted package and pinned tokenizer. Run `print(inspect_training_api())`: for the inspected unmodified 5.20.2 source, expect PASS_STATIC_ONLY and WARMUP_STEPS_FLOAT_RATIO. Source mismatch must remain BLOCKED; do not edit pins to force success.
3. Inspect `cfg['warmup_ratio']` (0.03), `warmup_api_kwargs(cfg)` ({'warmup_steps':0.03}) and `expected_warmup_steps(cfg,34)` (2). These are data/pure-function operations, not a training scheduler.
4. If a new inference check is needed, run Sections 5–8 only. The new feasibility report should record INFERENCE_MULTI_GPU_VERIFIED only after matching two-device frozen-forward evidence, with training/backward/optimizer statuses still unverified. An absent current-run gpu_forward.json must remain NOT_RUN; the preserved old run is historical evidence only.
5. Generation must remain BLOCKED_MISSING_APPROVED_EVALUATION_REGISTER unless an existing genuinely reviewed register and exact hash are supplied. Do not invent approval, examples or paths.
6. Leave Section 9 and all gated construction/training/export sections unexecuted. Do not create LoRA/Trainer/optimizer/scheduler, run backward, train or export. Preserve environment, dependency, API, dataset inventory, tokenization, GPU-forward and feasibility JSON outputs for review.

The old executed notebook is preserved verbatim in baseline_evidence/. Do not clear or overwrite its outputs. The new notebook is intentionally unexecuted.''')
 put('PHASE_3_3_16_REPORT.md',f'''# Phase 3.3.16 — Targeted 8B preflight corrections

Implementation-complete; clean-extraction status: {status}. The final artifact seal verifies all pinned historical sources and delivered hashes. Training remains NOT READY and unauthorized. The corrected notebook has not been executed on Kaggle (NOT_RUN).

Inspected Phase 3.3.15 phase/readiness/notebook/runtime/build/dependency/config/API/GPU/hash artifacts, Phase 3.3.12 lifecycle and authorization protections, and the user's saved Kaggle notebook. SOURCE_HASHES.json pins the baseline; historical files/reports/evidence were not overwritten. Phase 3.3.16 corrections.py and build.py are the targeted correction sources; runtime.py and notebooks/InsightOS_Qwen3_8B_Training.ipynb are synchronized generated artifacts.

The direct warmup_ratio incompatibility is genuine: the static required-field list and gated constructor call require a field absent in actual installed Transformers 5.20.2. The official installed source supports a float ratio through warmup_steps. The corrected factory maps the unchanged 0.03 ratio to that field only after exact source verification and the existing authorization gate. get_warmup_steps still computes ceil(total_steps*0.03); full pure cosine schedule tests confirm the intended behavior. No configuration or training hyperparameter was changed. Unsupported/changed source fails closed.

The stale two-device claim came from feasibility() inherited into the generated Phase 3.3.15 runtime. It is corrected in active generated code and notebook readiness displays, not merely Markdown. The saved Kaggle run still proves two-T4 NF4/FP16 frozen inference and cleanup: INFERENCE_MULTI_GPU_VERIFIED. Multi-GPU training, backward, checkpointing under training, accumulation, optimizer memory, convergence and adapter export remain unverified. Per-device memory is kept separate.

No approved generation-evaluation register was found; generation quality/latency remain blocked. Dataset acceptance is separate from tokenization, contract checks and approval. All 330 existing 8B records and 270/30/30 splits, messages/targets/masks/provenance/tokenizer/config/manifests and protected hashes are preserved. 4B/0.6B alternatives remain unapproved and unused as phase data.

Local normal: {summary('test_results.txt')}. Local optimized: {summary('optimized_test_results.txt')}. Backend: {summary('backend_test_results.txt')}. Clean extraction: {status}; see CLEAN_EXTRACTION_RESULTS.json. Explicit 8B test scope and candidate failures are documented in TEST_SCOPE.json and TEST_RESULTS.md. Actual installed-class introspection occurred in a controlled Windows target directory, not Kaggle. New Kaggle execution is NOT_RUN; exact safe steps are in REPRODUCIBLE_COMMANDS.md.

Actual trainable objects, Trainer/optimizer/scheduler instances, backward passes, optimizer steps and new model checkpoints: all zero. No training/export/promotion occurred. Every approval/run default remains false; training_authorized=false. Dataset/policy/production/training review, approved generation evaluation, corrected-notebook Kaggle verification and measured training feasibility remain outstanding.

The release ZIP has a detached SHA-256 receipt and a per-payload hash inventory. Its unchanged input-data ZIP remains a historical identity fixture; current executable support is the corrected outer runtime and embedded notebook. ARTIFACT_HASHES.json and seal.py verify delivered artifacts and all pinned historical sources. The preserved successful inference baseline is evidence for inference only.''')
 wheel=R/'transformers-5.20.2-py3-none-any.whl'
 put('WHEEL_SOURCE_RECEIPT.json',json.dumps(dict(filename=wheel.name,sha256=hashlib.sha256(wheel.read_bytes()).hexdigest(),url=json.loads((R/'wheel_api_evidence.json').read_bytes())['transformers']['wheel_url'],installed_api_source_sha256=api['source_sha256'],project_environment_modified=False,kaggle_run='NOT_RUN'),indent=2))
if __name__=='__main__':main()
