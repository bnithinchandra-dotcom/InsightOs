# Reproducible commands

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

Kaggle: attach the model-specific existing dataset/package, open the corresponding Training.ipynb, inspect INPUT_OVERRIDE and output location, then execute A/B. 8B defaults to the exact supplied authoritative root. 4B/0.6B must receive independently established roots. C explicitly denies with default approvals; D/E remain disabled. An unknown manifest or layout is a blocker requiring review; do not edit dataset contents or hashes to force acceptance. No Kaggle execution is claimed.
