# Windows portability and distribution

Audit date: 2026-12-16. Current checkout; audit only.


Current verdict: **not portable-release ready**. This Windows host is not a clean second laptop. The launcher is implemented but blocked by dependency/migration issues; no installer, managed service bootstrap, signed binary, update/rollback or verified backup/restore workflow was found in active application sources.

| Option | Fit | Prerequisites and gaps | Recommendation |
|---|---|---|---|
| Local web + automated launcher | Reuses React/FastAPI and existing PostgreSQL contracts | Bundle/provision Python runtime, built frontend, PostgreSQL, object storage choice, Ollama prerequisite, configuration/secrets, port checks and shutdown | First Draft 1 candidate; smallest architectural change, still implementation required |
| Hybrid desktop shell (e.g. Tauri/WebView2) | Can reuse web UI and backend sidecars | Shell/IPC, managed sidecars, signed installer, WebView2 runtime, updater, privilege/port ownership all absent | Later packaging option after supported stack acceptance |
| Full native rewrite | Low reuse of current product | Rebuild UI/contracts and retest whole application | No justification for Draft 1; conflicts with retaining existing architecture |

Prefer a managed PostgreSQL runtime initially because upload concurrency and PostgresSaver already require it. SQLite is not a drop-in replacement. Filesystem storage is implemented but needs recovery verification; deciding it over MinIO requires supported-stack testing. A desktop shell alone does not repair the backend.

`local_paths.py` and `database.py` contain per-user storage/SQLite selection; `local_runner.py` sets desktop mode, migrates and binds loopback. Missing release work includes clean-account directory permissions, explicit configuration and secret generation, dependency locking/provisioning, model endpoint checks, persistent graph setup, static frontend serving, port conflict selection, logs/support bundle redaction, safe startup/shutdown, disk-space preflight, backup/restore, migration rollback strategy, signing, updates and uninstall data-retention policy. No admin requirement or offline success is asserted without installer evidence. Source paths containing spaces must work.

Measured host: Windows 11 AMD64, Python 3.14.3, Node 24.13.1/npm 11.8, 16 logical CPUs, approximately 15.7 GiB physical RAM; only about 2.7 GiB available at the environment snapshot. nvidia-smi was not found on PATH: this is not proof that no GPU exists. Base model tag weights are approximately 5.225 GB (8B), 2.497 GB (4B-instruct), 0.523 GB (0.6B). About 8.25 GB of weights alone is not a RAM requirement: KV caches, context, OS, services, upload/Arrow buffers and concurrent processes add overhead. No defensible minimum or comfortable recommended hardware specification can be certified from these probes. Benchmark cold/warm latency, peak RAM/VRAM and maximum intended dataset size on target machines before setting requirements. Retain existing models; no automatic downloads occurred.

Official deployment references: [Ollama Windows](https://docs.ollama.com/windows) documents native Windows prerequisites/local API and model storage; [WebView2 distribution](https://learn.microsoft.com/en-us/microsoft-edge/webview2/concepts/distribution) requires runtime provisioning for a WebView2 application. These references describe prerequisites, not proof InsightOS is packaged or portable.

Acceptance: clean second Windows account/laptop, no repository or developer tools, supported installer/bootstrap, offline behavior explicitly defined, actual browser/webview A-G, model ownership/resource policy, restart, upgrade, backup/restore and uninstall. All are currently unverified or missing. Do not equate this host's frontend build with portability.
