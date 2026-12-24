# Reproducible commands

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

The old executed notebook is preserved verbatim in baseline_evidence/. Do not clear or overwrite its outputs. The new notebook is intentionally unexecuted.
