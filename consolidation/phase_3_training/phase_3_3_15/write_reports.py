"""Evidence-backed documentation; Kaggle claims are deliberately absent."""
import json
from pathlib import Path
R=Path(__file__).resolve().parent

def put(name,text):(R/name).write_text(text.strip()+'\n',encoding='utf8')
def main():
 actual=json.loads((R/'ACTUAL_TOKENIZER_RESULTS.json').read_bytes())
 table='''| Area | 8B | 4B | 0.6B |
|---|---|---|---|
| Dataset path resolved | Exact mount configured; Kaggle inspection pending | BLOCKED; INPUT_OVERRIDE required | BLOCKED; INPUT_OVERRIDE required |
| Dataset integrity | Local protected hashes PASS | Local prior alternative PASS | Local prior alternative PASS |
| Tokenization parity | Local + extracted 330/330 | Local + extracted 300/300 alternative | Local + extracted 300/300 alternative |
| Masking validation | Local PASS | Local PASS alternative | Local PASS alternative |
| Collator validation | Local PASS | Local PASS alternative | Local PASS alternative |
| Production contract | Automated 330/330; human approval false | Automated 300/300; human approval false | Automated 300/300; human approval false |
| Provenance | Lineage verified; policy review pending | Unapproved synthetic alternative | Unapproved synthetic alternative |
| Environment compatibility | Local tokenizer PASS; Kaggle untested | Local tokenizer PASS; Kaggle untested | Local tokenizer PASS; Kaggle untested |
| Base-model loading | NOT TESTED | NOT TESTED | NOT TESTED |
| Inference preflight | NOT TESTED | NOT TESTED | NOT TESTED |
| GPU memory evidence | BLOCKED; local CPU only | BLOCKED; local CPU only | BLOCKED; local CPU only |
| Authorization gate | Default denial tested | Default denial tested | Default denial tested |
| Training authorized | NO | NO | NO |'''
 put('TRAINING_READINESS.md','# Training readiness — NOT READY\n\n'+table+'''\n
Technical acceptance does not grant human approval. No training, backward pass, adapter attachment, optimizer, checkpoint export, promotion or deployment was performed. Extracted verification concerns the preserved local packages, not a Kaggle-mounted copy. 4B/0.6B results refer only to the inherited unapproved alternatives; they do not resolve the required approved dataset selection.''')
 put('NOTEBOOK_IMPLEMENTATION_REPORT.md','''# Notebook implementation

Audited Phase 3.3.12 lifecycle and Phase 3.3.14 runtime, shared support, notebook cells, manifests, masks and security tests. The new build uses the audited lifecycle as a preserved foundation and rewrites the runtime integration and execution stages rather than renaming notebooks.

Changes: direct list-versus-tokenizer-output comparison replaced by strict input_ids extraction; authoritative 8B root and ambiguity-denying recursive inventory added; 4B/0.6B require explicit independent roots; observed Python/Torch/CUDA versions become recorded differences rather than an unconditional exact-image blocker; active dependency closures and per-device NF4 kernels still must pass. Old post-training evaluation/export cells were removed from the notebook. D revalidates authorization and stays disabled, E sets training/export false. Shared gated constructors remain available for audit, with the legacy load_model denial stub intact.

A identifies runtime/dependencies/devices, resolves and verifies dataset identity, loads the pinned tokenizer, validates masks/collation and reports configuration. B loads frozen base weights, checks pinned identity, tests forward execution and approved evaluation generation, then cleans up in finally. C independently denies absent approvals. D and E do not construct or run training in this phase. Generation latency remains blocked without the existing independently approved evaluation register; no new prompts/registers were fabricated.

Every notebook embeds the same support runtime; each model ZIP also includes that runtime and its own config/mask/data/metadata. No pip installation or downgrade occurs automatically. Notebook outputs and execution counts are empty. `validate.py` reopens JSON, validates structure and compiles every code cell; lifecycle tests execute actual preflight cells with instrumented model dependencies. These instrumented tests are not GPU evidence.

Model ID/revision, tokenizer hashes, roles, NF4 precision, LoRA, training argument AST and all configuration bytes are preserved. See kaggle_inputs/<model>/config.json. The observed Transformers 5.20.2 wheel lacks the preserved warmup_ratio interface; training stays blocked rather than translating hyperparameters.''')
 put('DATASET_INTEGRATION_REPORT.md','''# Dataset integration

8B authoritative runtime root: `/kaggle/input/datasets/nithinchandrab/insightos2-datasets-8b`. This Windows host has no Kaggle mount; its actual directory has NOT been inspected. The notebook inventories that exact root recursively before selecting any files. Missing root, missing/unknown manifest or multiple dataset manifests stops execution. No fallback root or substitute dataset is selected. Only the original 3.3.14 or rebuilt 3.3.15 pinned package manifest is accepted; a different legitimate layout is explicitly blocked pending inspection, not guessed. Known split names are used only after the package's manifest identity and full file inventory have been verified.

4B/0.6B Kaggle paths are not established by the inspected 3.3.12/3.3.14 packages. A historical hardcoded 0.6B bundle path in backend generation code is not evidence that the corresponding approved independent mount exists. INPUT_OVERRIDE must name the independent model package. The original and rebuilt package manifests are pinned, and the model key/revision/configuration must match. No 8B substitution is permitted.

The inherited 4B/0.6B packages are unapproved synthetic alternatives, as their original quality.json explicitly states. They are retained byte-for-byte for audit and tokenizer compatibility, not accepted as approved training data. Approved source integration for those models remains BLOCKED. No additional training datasets were downloaded and no training examples were generated.

Local splits: 8B 270/30/30; 4B alternative 240/30/30; 0.6B alternative 240/30/30. Original manifests are available in the prior phase and SOURCE_HASHES.json pins their hashes; rebuilt manifests retain parent hashes. All original data, config, lineage, quarantine and quality bytes are preserved. Per-record SHA256 inventories and independent contract results are in actual_tokenizer_evidence/<key>/. No records were added, removed, rewritten, reassigned or truncated. Hash verification, record identities, conversation duplicates and source-group leakage checks run for every split, with held-out data kept separate from train/validation.

Runtime dataset_inventory.json records the directory inventory, exact source manifest and digest, original manifest contents, resolved split paths, counts and quality/governance state. Technical integrity, tokenization, masking, contract acceptance, provenance and human/training approval remain distinct.''')
 parity=['# Tokenization parity repair','', 'Root cause: BatchEncoding is a mapping; comparing the custom token list directly with that mapping compares incompatible representations. input_ids must be extracted.','', 'tokenizer_compat.input_ids accepts a flat integer list/tuple or Mapping[input_ids]. Tensor/array values are converted without dtype coercion and validated. Explicit batches require batched=True; nested single results, empty results, bool/float/negative IDs, missing keys and mixed shapes are rejected. No flattening, token removal or truncation occurs. require_exact_parity compares the full sequences and records lengths, first differing index and nearby token IDs on mismatch. Existing add_generation_prompt=False and enable_thinking=False settings and assistant masking remain unchanged.','', '| Model | Train | Validation | Held-out | Total |','|---|---:|---:|---:|---:|']
 for key,v in actual.items():
  c=v['independent_parity'];parity.append('| '+key+' | '+' | '.join(str(c[s]['exact'])+'/'+str(c[s]['records']) for s in ['train','validation','held_out'])+' | '+str(sum(c[s]['exact'] for s in c))+' |')
 parity+=['','8B first record: 922 custom tokens, 922 HF tokens, exact equality. Independently repeated with each actual model tokenizer and masking implementation. Both default list output and actual BatchEncoding from return_dict=True are compared directly for every record, independently of the compatibility helper. All package tokenizer/tokenizer_config hashes match their pinned values. No base model weights are loaded.','', 'Local Transformers 4.57.3 differs from observed Kaggle 5.20.2. Actual Kaggle tokenizer API and runtime tests remain pending. Distribution extraction repeats these checks with original repository reads denied. See ACTUAL_TOKENIZER_RESULTS.json and FINAL_EXTRACTION_VERIFICATION.json.','', 'Every split has zero overlength records and zero truncation. Full length distributions, target counts, percentiles and failures appear in actual_tokenizer_evidence/<key>/tokenization.json. Any failure denies completion of tokenization rather than permitting partial training.']
 put('TOKENIZATION_PARITY_REPORT.md','\n'.join(parity))
 put('ENVIRONMENT_COMPATIBILITY_REPORT.md','''# Environment compatibility

LOCAL_ENVIRONMENT.json records actual local package metadata, separate inference/training dependency closures and a static API inspection without Trainer instantiation. Local host is Windows, Python 3.14, Torch 2.14.0+cpu and Transformers 4.57.3. This is not the Kaggle environment. Tokenizer-only tests pass; CUDA NF4 and full inference compatibility are not established locally.

Kaggle notebooks inspect installed versions, active dependency closure conflicts, Qwen3 support, each CUDA device and frozen NF4 Linear4bit(16,16) forward probes. No package versions are silently changed. Differences from the earlier Python 3.13/Torch 2.11+cu130 image are reported. Linux CUDA, dependency/import compatibility and real kernel success are required; no global pip-check error automatically denies inference for unrelated consumers. Training API validation is independent and occurs without importing Trainer or constructing training objects. Prior wheel_api_evidence.json is inherited historical wheel-source evidence, not a new Kaggle measurement.

The prior Transformers 5.20.2 source inspection reports the preserved warmup_ratio training API blocker. No automatic translation or downgrade was introduced. Current Kaggle compatibility remains NOT TESTED.''')
 put('GPU_PREFLIGHT_REPORT.md','''# GPU preflight

No GPU is available locally (LOCAL_GPU.json). No base-model load, real inference, generation latency, NF4 kernel, VRAM peak, backward pass or optimizer feasibility was measured. Kaggle execution remains required for every model.

Runtime records GPU count, names, capability and independent per-device memory statistics. The existing reviewed 8B frozen inference device policy requires two CUDA devices with individual budgets; 4B/0.6B use CUDA:0. Training placement is unchanged. Two T4 memory pools are never summed as unified allocatable memory. Model weights are frozen before forward checks, pinned weight hashes and quantization are verified, load/forward/generation evidence is written, and model/GPU cleanup is performed even on failure. Generation needs the preserved approved register and is blocked when it is absent. Instrumented lifecycle tests validate ordering and failure cleanup only.''')
 put('AUTHORIZATION_SECURITY_REPORT.md','''# Authorization security

All dataset, policy, synthetic alternative, owner training, GPU and production approvals remain false. Success in tokenization or technical contract validation never changes approvals. The 4B/0.6B synthetic-data flags remain false.

Retained Phase 3.3.12/3.3.14 defenses validate independent exact-boolean approvals, pinned model/config/package identity, dataset hashes, reviewed GPU/environment evidence and resource cleanup before trainable construction. Every public trainable model/Trainer/training/export entry point revalidates authorization. Unknown models, stale/missing/changed evidence, changed data/config, unbound/frozen models and invalid recovery identity are denied. The legacy load_model() entry point still explicitly denies.

Tests cover runtime, embedded notebook support and ZIP module surfaces. Real pre-authorization cells run with instrumented frozen forward checks while PEFT/datasets/Trainer constructors are denied. Normal and optimized Python verification ensures security checks do not disappear with assertions. New notebooks remove the old post-training cells and retain explicit denial at C/D, with E training/export flags false. Test approval fixtures exercise gate validation only; they do not authorize this repository or construct training objects.''')
 put('REPRODUCIBLE_COMMANDS.md','''# Reproducible commands

From the repository root in PowerShell:

```powershell
$py = (Resolve-Path .venv/Scripts/python.exe).Path
$phase = 'consolidation/phase_3_training/phase_3_3_15'
& $py "$phase/build.py"
& $py "$phase/validate.py"
& $py "$phase/verify_actual_tokenizers.py"
Push-Location $phase
& $py -m pytest -c pytest.ini -q
& $py -O -m pytest -c pytest.ini -q
Pop-Location
& $py "$phase/release.py"
& $py "$phase/run_independent.py" "$phase/InsightOS_Phase_3_3_15_Runtime.zip" 'consolidation/phase_3_training/phase_3_3_15_independent_new' "$phase/FINAL_EXTRACTION_VERIFICATION.json" --forbid-source (Get-Location).Path
& $py "$phase/seal.py"
```

Use a fresh extraction directory for every independent run. Cached pinned tokenizer files and the local verification dependencies are required; the tokenizer script uses local_files_only=True and never downloads training datasets. Tests require pytest, transformers, tokenizers, torch, jinja2, packaging and jsonschema. No installers are invoked. Full Kaggle GPU dependencies are checked by each notebook.

Backend regressions:

```powershell
$env:PYTHONPATH='backend;backend/training/finetuning/src;consolidation/phase_3_training/phase_3_3_15'
& $py -m pytest -p workspace_temp backend/tests/test_visualization_contract.py backend/tests/test_interpretation_selection_schema.py backend/training/finetuning/tests/test_training_export.py -q -o addopts=''
```

Host temporary-directory ACL restrictions affect three export regressions. workspace_temp supplies unique workspace test folders without changing source datasets.

Kaggle: attach the model-specific existing dataset/package, open the corresponding Training.ipynb, inspect INPUT_OVERRIDE and output location, then execute A/B. 8B defaults to the exact supplied authoritative root. 4B/0.6B must receive independently established roots. C explicitly denies with default approvals; D/E remain disabled. An unknown manifest or layout is a blocker requiring review; do not edit dataset contents or hashes to force acceptance. No Kaggle execution is claimed.''')
 put('TEST_RESULTS.md','''# Test results

See test_results.txt and optimized_test_results.txt for final local normal/optimized suite results, and FINAL_EXTRACTION_VERIFICATION.json for isolated validate/normal/optimized/actual-tokenizer subprocess results. The independent run extracts every model ZIP, denies reads from the original repository except installed dependencies and the new extraction, and verifies package byte hashes and datasets before testing.

Tests cover strict BatchEncoding/list/batch shape compatibility, invalid types, special tokens, genuine mismatches, protected manifest and split identities, no source-group/conversation leakage, record/config preservation, pinned model roles/revisions/LoRA, masks/collators and lifecycle/security rejection across three code surfaces. Actual tokenizer evidence separately covers every original record for every model.

Backend regression: 26 passed, 3 failed due host WinError 5 on tempfile.mkdtemp export staging directories; see backend_test_results.txt. These regressions are not claimed passed. No backend implementation was changed. Early candidate test failures (missing inherited evidence, obsolete notebook cell indexes and restricted pytest temporary roots) were corrected in the final verification harness; they are not model-runtime evidence.

No actual Kaggle or GPU test was run. Independent local verification cannot replace that evidence.''')
 put('PHASE_3_3_15_REPORT.md','# Phase 3.3.15 — Engineering correction and remaining blockers\n\nImplemented three model-specific notebooks and deterministic self-contained input ZIPs, strict tokenizer API normalization, verified dataset discovery and retained default-deny lifecycle. Actual cached tokenizers independently reproduce 8B 330/330 and 4B/0.6B 300/300 each. All protected data/configuration bytes are preserved. No training occurred.\n\n'+table+'''\n
Implemented and locally tested are distinct from Kaggle-tested. The extracted distribution is independently checked with original source reads denied; FINAL_EXTRACTION_VERIFICATION.json contains exit codes and detailed results. No Kaggle validation is claimed. All models remain NOT READY for training.

Remaining blockers: inspect the actual authoritative 8B Kaggle directory; supply/verify approved independent 4B/0.6B dataset mounts and selection (the inherited alternatives remain unapproved); run actual Kaggle dependency/NF4/base-model/forward/memory tests; supply a pre-existing approved evaluation register for generation latency; resolve the preserved training API mismatch where applicable; obtain independent dataset, policy and training approvals outside this phase. Three backend export regressions also remain blocked by host staging-directory ACLs.

Read TOKENIZATION_PARITY_REPORT.md for the confirmed bug and independent comparisons; DATASET_INTEGRATION_REPORT.md for source identity limitations; NOTEBOOK_IMPLEMENTATION_REPORT.md and AUTHORIZATION_SECURITY_REPORT.md for execution flow. ARTIFACT_HASHES.json seals delivered artifacts; SOURCE_HASHES.json pins audited parent inputs. No dataset, approval, training configuration or protected source was semantically transformed.''')
if __name__=='__main__':main()
