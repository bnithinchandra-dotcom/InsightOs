# Final Documentation Readiness Report

## Scope and disposition

This is the audit-only final evidence package requested for Stage 2. Exactly
seven new reports were created under
`consolidation/stage-2-remediation/documentation/final-evidence/`. No Markdown
was copied, no target documentation was modified, no prior report was
overwritten, and no source worktree or preservation backup was changed. Stage 3
is not authorized.

## Results

- **Primary-only Markdown:** independently rehashed 22 primary-only records
  and their `primary-20261208T174303Z` preservation copies. All 22 source
  hashes match their backup hashes. All 22 corresponding active target paths
  are absent. The CSV records each document's unique technical subject and a
  recommendation for future active or archival accessibility. Backup
  integrity is not active documentation integration.
- **Unresolved paths:** all seven occurrences are resolved by evidence:
  three are external `landslide-ai` references, three identify a loader
  generated into a training ZIP and covered by its archive test, and one is a
  `.py.mako` suffix-parser false positive. No actual missing InsightOS code
  was established among these seven.
- **Behavior checks:** dashboard quota enforcement and the 24,000-token/five
  hour account limit are present in code; source tests cover the specified
  cases but were not run in this final audit. The dashboard denial text says
  “this week” despite a three-hour cooldown, and the UI formats a
  `window_days` field that the backend quota response does not return. The
  frontend test mock hardcodes seven days. The prior frontend test/build report
  records 18 files/137 tests and a successful build, but its exact command and
  raw console output are not retained. Migration, complete-backend-suite and
  app-smoke historical claims remain unverified/not verifiable.
- **WSL provenance:** Ubuntu 24.04.2 LTS / WSL2 and four Python environments
  were inspected. The checked environments have no PyTorch, Transformers,
  PEFT, bitsandbytes, Accelerate, TRL, Datasets or pip. GPU/CUDA availability
  could not be established. Training/evaluation source and unexecuted
  configurations exist, but approved datasets and a final model checkpoint do
  not.
- **Model artifacts:** the synthetic adapter and all six companion files match
  the Windows primary and both primary preservation snapshots by SHA-256. The
  8B/0.6B final-training bundle is blocked and has differing WSL/Windows
  variants. A Windows Qwen3-0.6B base model is preserved, but is not established
  as the exact Unsloth quantized model used by the adapter. No reproducible
  final-model run is established.

## Report inventory

1. `primary_documentation_backup_hash_verification.csv` — 22 source/backup
   SHA-256 comparisons, active-target presence and per-document accessibility
   guidance.
2. `unresolved_path_reference_resolution.md` — seven occurrences, origins,
   evidence and dispositions.
3. `complete_documentation_behavior_verification.csv` — seven checks mapped
   to implementation, test evidence and the requested status vocabulary.
4. `wsl_environment_inventory.md` — WSL environment, scripts, configurations,
   package/hardware availability and evidence limitations.
5. `wsl_model_artifact_provenance.csv` — WSL/Windows/backup artifact locations,
   observed artifact sizes/hashes and mismatches. Its observed hash/size fields
   refer to the artifact at the populated WSL path, or to the Windows primary
   path for Windows-only records.
6. `model_development_reproducibility_report.md` — reproducibility conclusion
   and missing prerequisites.
7. `final_documentation_readiness_report.md` — this summary, commands, files,
   outcomes and unresolved risks.

## Commands executed in this final audit

Read-only commands and inline standard-library inspection were used:

```powershell
wsl.exe --list --verbose
wsl.exe -d Ubuntu -- sha256sum /home/nithin/.cache/insightos/incoming/insightos_qwen3_0_6b_validated.zip /home/nithin/.cache/insightos/qwen3_0_6b_final/insightos_qwen3_0_6b_training_ready_bundle.zip /home/nithin/.cache/insightos/qwen3_0_6b_final/insightos_qwen3_0_6b_final_training_data.zip /home/nithin/.cache/insightos/training_exports/insightos_qwen3_0_6b_training_bundle.zip /home/nithin/.cache/insightos/training_exports/insightos_qwen3_0_6b_storytelling_enriched_bundle.zip
wsl.exe -d Ubuntu -- python3 -
wsl.exe -d Ubuntu -- bash -lc 'command -v nvidia-smi || echo nvidia-smi-unavailable; command -v nvcc || echo nvcc-unavailable; test -e /dev/dxg && echo dxg-device-present || echo dxg-device-absent; test -d /home/nithin/.cache/huggingface && echo hf-cache-present || echo hf-cache-absent; find /home/nithin/.cache/insightos -type f \( -name "*.safetensors" -o -name "*.bin" -o -name "*.pt" -o -name "*.pth" -o -name "*.gguf" \) -printf "%p %s bytes\n" 2>/dev/null | sort'
Get-FileHash -LiteralPath <inspected-file> -Algorithm SHA256
Get-ChildItem -LiteralPath <worktree-or-backup-root> -Filter <exact-artifact-name> -File -Recurse -ErrorAction SilentlyContinue
Test-Path -LiteralPath <inspected-path>
```

The `python3 -` calls received inline, read-only Python through stdin. The code
used standard-library file, JSON, ZIP, hashing, environment and metadata reads;
it did not import or execute the project training scripts or notebook cells.
The PowerShell archive search used the exact known ZIP filenames against the
primary, acceptance and `_preservation` roots. Targeted `rg` searches and
bounded file reads were used for the path, quota and test-source checks.

No `pip install`, pytest run, migration, Docker command, model download,
training, inference, notebook execution, archive extraction, service startup,
or Git mutation was performed in this final audit. The previous frontend
report records passing tests/build but does not retain the exact runner
command. The previous backend report records the failed `python -m pytest
--version` probe and unavailable dependencies; no raw historical backend or
migration logs were available.

The provenance CSV was then parsed read-only with PowerShell `Import-Csv`:
18 data rows and nine columns were confirmed, with no blank artifact IDs.
During this validation, the Windows-only `merges.txt` digest was found to be
65 characters and was independently recomputed from the primary and both
preservation copies. All three returned the same SHA-256; the CSV now records
that value. The exact hash commands were:

```powershell
Get-FileHash -LiteralPath 'C:\Users\NITHIN\Desktop\InsightOs\backend\artifacts\qwen3-0.6b-hf-c1899de\merges.txt' -Algorithm SHA256
Get-FileHash -LiteralPath 'C:\Users\NITHIN\Desktop\InsightOs2\_preservation\primary-20261208T173808Z\backend\artifacts\qwen3-0.6b-hf-c1899de\merges.txt' -Algorithm SHA256
Get-FileHash -LiteralPath 'C:\Users\NITHIN\Desktop\InsightOs2\_preservation\primary-20261208T174303Z\backend\artifacts\qwen3-0.6b-hf-c1899de\merges.txt' -Algorithm SHA256
```

## Files and evidence inspected

- Existing audit evidence:
  `consolidation/documentation-audit/documentation_pull_manifest.csv`,
  `documentation_code_verification.csv`,
  `unresolved_reference_investigation.csv`,
  `documentation_reconciliation_summary.md`,
  and `documentation_worktree_inventory.csv`.
- All 22 primary-only Markdown files and their mapped preservation copies, as
  listed in `primary_documentation_backup_hash_verification.csv`.
- Path-reference evidence:
  primary `backend/QWEN3_FINE_TUNING_PREPARATION.md`,
  `backend/training/finetuning/docs/training_export/README.md`,
  `backend/training/finetuning/src/insightos_training/training_export/pipeline.py`,
  `backend/training/finetuning/tests/test_training_export.py`, and target
  `consolidation/stage-2-remediation/hash_difference_review.md`.
- Quota implementation and tests:
  `backend/app/agent/dashboard_quota.py`,
  `backend/app/agent/account_budget.py`,
  `backend/app/agent/api.py`,
  `backend/app/main.py`,
  `backend/tests/test_dashboard_quota.py`,
  `backend/tests/test_account_model_budget.py`,
  `frontend/src/Dashboards.jsx`,
  `frontend/src/Dashboards.test.jsx`,
  `frontend/src/api.js`, and `frontend/src/DashboardWorkspace.jsx`.
- Historical validation evidence:
  `consolidation/stage-2/quota_policy_and_implementation_report.md`,
  `migration_reconciliation_report.md`, `backend_test_report.md`,
  `frontend_test_report.md`, and `application_smoke_test_report.md`.
- WSL source/config/manifests:
  `backend/training/reference_eda/train_lora.py`,
  `evaluate_adapter.py`, `configs/qwen3-0.6b.json`,
  `dataset_v3/release_manifest.json`, `review_manifest.json`, and
  `dataset_report.json`;
  `backend/training/milestone5/qlora_v1/qlora_config.yaml` and
  `prepare_dataset.py`;
  `backend/training/milestone5/qlora_v2/APPROVED_DATASET_MANIFEST.json`;
  `backend/training/finetuning/configs/qwen3_0_6b_reference_training.yaml`,
  `notebooks/qwen3_0_6b_final_training.ipynb`, and
  `src/insightos_training/qwen3_0_6b_final/pipeline.py`.
- WSL model artifacts, incoming/training ZIP manifests and members, adapter
  config/tokenizer files, plus Windows primary, acceptance and both primary
  preservation snapshots for the matching artifact names. Detailed paths and
  hashes are in `wsl_model_artifact_provenance.csv`.

## Unavailable evidence and unresolved risks

- No base-model revision for the synthetic Unsloth adapter; its adapter config
  revision is null.
- No approved final training/evaluation split, verified GPU/CUDA runtime,
  installed model dependencies, final checkpoint, completed final run log or
  independent quality metrics.
- The WSL final-training directory and archived training-ready bundle disagree
  on target counts; the WSL and Windows training-ready ZIPs differ in four
  member contents. Both remain blocked/unapproved, but the authoritative
  snapshot is unresolved.
- A local Windows Qwen3-0.6B model exists, but its identity/revision and
  quantization do not establish it as the adapter's named Unsloth base.
- The dashboard quota copy/UI field mismatch is present in code and was not
  changed. The three-hour expiry boundary is not directly covered by the
  inspected focused dashboard test.
- Backend suite, migration chain and application smoke remain unverified; no
  historical raw logs were found.

No documentation changes or Stage 3 actions are authorized by this report.
