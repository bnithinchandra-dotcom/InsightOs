# Reproducible commands

From repository root in PowerShell:

```powershell
$py=(Resolve-Path .venv/Scripts/python.exe).Path
$p='consolidation/phase_3_training/phase_3_3_17'
# SOURCE_HASHES.json is frozen; do not overwrite it.
& $py -B "$p/verify_notebook_evidence.py"
& $py -B "$p/verify_tokenizer.py"
& $py -B "$p/audit.py"
& $py -B "$p/audit_evaluation.py"
Push-Location $p
& $py -B -m pytest -c pytest.ini -q
& $py -B -O -m pytest -c pytest.ini -q
& $py -B -I run_backend_tests.py
Pop-Location
& $py -B "$p/write_reports.py"
& $py -B "$p/seal.py"
```

Keep original source paths available; no substitute dataset is created. Cached pinned tokenizer files are required; local_files_only=True prevents downloads. Existing transformers/tokenizers/jinja2/torch collation, Pydantic, jsonschema and pytest dependencies are used. No Trainer/optimizer/scheduler is instantiated. Scripts are verification artifacts, not changes to the training pipeline.

The repository scan can vary as unrelated tests create artifacts; inspect candidates/issues and never infer approval from a boolean. Two unrelated changing dashboard paths are explicitly documented. Any other frozen-source change fails; do not reseal original hashes to force success. New drift must be documented transparently.

Backend runner binds app/tests imports to this checkout without altering assertions or sources. Controlled temporary locations are available via audit_temp.py; the recorded failure is a residency assertion, not an ACL issue. Do not suppress it. Reports read UTF-16 BOM or UTF-8 logs. The artifact seal excludes itself and ephemeral caches/test temp folders. Keep any later human response separate from this frozen audit. Do not execute Kaggle training cells.
