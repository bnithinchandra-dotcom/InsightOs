# Reproducible audit commands

Audit date: 2026-12-16. Current checkout; audit only.


Run from the repository root in PowerShell. Do not point any command at existing user databases or object stores. All execution wrappers select audit-local paths, disable bytecode writes and redact known inherited secret values. The Python audit guard rejects writes outside this audit directory. Frontend configs direct cache/build output here.

```powershell
.venv/Scripts/python.exe -B consolidation/draft_1/phase_1_audit/probe_environment.py
.venv/Scripts/python.exe -B consolidation/draft_1/phase_1_audit/runner.py backend
.venv/Scripts/python.exe -B consolidation/draft_1/phase_1_audit/frontend_checks.py
.venv/Scripts/python.exe -B consolidation/draft_1/phase_1_audit/frontend_native_checks.py
.venv/Scripts/python.exe -B consolidation/draft_1/phase_1_audit/model_diagnostic.py
```

The initial frontend helpers contain historical failed attempts; successful commands are the exact arrays/cwd in frontend_unit_unrestricted.receipt.json and frontend_build_unrestricted.receipt.json. Backend native command is in backend_native.receipt.json. Use runner.run with those arrays and runner.env_for under a NEW audit-local run directory; the native wrapper adds an empty bytecode prefix and retains write guards. Outside-sandbox execution was used only for process/temp permission limitations. Do not call backend_entry directly without the wrapper's isolated environment.

ASGI helpers must also run via runner.run/env_for: initial isolated_journeys import fails on missing Uvicorn; isolated_asgi_journeys runs direct Alembic then storage; asgi_component_probe deliberately creates only the current-model fixture. Their exact commands/cwd are recorded in corresponding receipts. Reuse of a fixture DB is not a fresh-install test; select a new runtime directory for each reproduction. Inspect internal step statuses even when process exit is zero.

inventory.py refuses to overwrite SOURCE_HASHES.json. Do not rerun baseline sealing or assemble_reports.py over existing deliverables. To reproduce source preservation compare each baseline SHA256 against current bytes; SOURCE_PRESERVATION_CHECK.json records the completed comparison. Test receipt JSON includes timestamps/durations/exit codes; logs contain actual failures. Access-restricted paths and unavailable services remain explicit, not silently omitted.

No install, network model pull, training, app source modification, deployment setting change or existing-data mutation is part of these commands. Ollama diagnostics use existing tags and process-only loopback endpoint; they may consume runtime resources but do not change model assignments on disk.
