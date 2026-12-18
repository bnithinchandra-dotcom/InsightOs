# Windows desktop architecture

**PROPOSED** for Windows x64. Validate Windows 11 first and qualify supported Windows 10 builds against WebView2, Ollama and the project's servicing policy. The installed application opens from the Start menu and becomes usable for deterministic analysis after provisioning local data services. Model setup is a separate, on-demand capability.

```mermaid
flowchart LR
    Site["Product website and signed releases"] --> Installer["Windows installer"]
    Installer --> Shell["Tauri 2 Rust supervisor"]
    UI["Bundled React and Vite in WebView2"] <-->|"Scoped native IPC"| Shell
    Shell <-->|"Pinned TLS and per-launch capability"| API["FastAPI sidecar on loopback"]
    API --> PG["Private PostgreSQL cluster"]
    API --> Objects["Private local object adapter"]
    API --> Graph["LangGraph and deterministic engines"]
    Graph --> PG
    Graph --> Ollama["Compatible local Ollama runtime"]
    Ollama --> Models["On-demand model store"]
    Objects --> Data["Per-user writable data root"]
    PG --> Data
```

## Existing boundaries and desktop changes

| Area | Evidence and status | Proposed desktop behavior |
|---|---|---|
| UI | **VERIFIED**. `frontend/src/main.jsx`, `App.jsx`, and `SessionGate.jsx` mount React, handle hash navigation and gate the workspace. `frontend/vite.config.js` serves dev/preview and proxies API traffic. | Package the Vite build as webview assets. Keep browser dev/preview wiring. Introduce a transport at `src/api.js` for desktop and select it using a trusted Tauri capability. Test deep links, fonts, worker asset URLs, theme and authenticated downloads under the packaged origin. |
| Backend | **VERIFIED**. `backend/Dockerfile` runs Uvicorn in a container and `app/main.py:lifespan` initializes the checkpoint pool. No desktop supervisor is present. | Run one FastAPI sidecar under the interactive user. Package a platform-specific directory with PyInstaller on Windows, including native modules, migrations and application resource files. Retain an app-local CPython distribution as fallback if frozen imports or native DLL loading fail. Evaluate both on clean VMs. [Tauri sidecars](https://v2.tauri.app/develop/sidecar/), [PyInstaller operating mode](https://pyinstaller.org/en/stable/operating-mode.html). |
| Processing | **VERIFIED**. Upload, normalization, quality, analytics and EDA are backend operations. `workflow_execution.py` and `agent/api.py` persist runs and recovery state. Browser-only bounded execution uses `executionWorker.js`. | Preserve real request cancellation and durable workflow status. Separate UI close from cancellation. Use an owned file handle and streamed multipart in desktop imports. Preserve parser and resource checks, idempotency, checksums and provenance. |
| Persistence | **VERIFIED**. `database.py`, `main.py:_try_acquire_upload_lock` and `agent/checkpointer.py` depend on PostgreSQL semantics. `normalization.py`, `eda.py` and main access MinIO. | Keep a privately supervised PostgreSQL cluster. Introduce a filesystem adapter only after object contract and migration parity. Keep hosted MinIO. Desktop Redis-free health needs an explicit profile. |
| Auth | **VERIFIED**. `auth.py:current_user` and `authorization.py` resolve signed DB sessions and check resource ancestry. | Bridge through native IPC with an in-memory native session jar and a separate per-launch transport guard. See the [security design](DESKTOP_SECURITY_COMPATIBILITY.md). |
| AI | **VERIFIED**. `agent/providers.py:OllamaProvider` speaks local HTTP with buffered chat. `model_router.py` and `model_lifecycle.py` govern execution. | Supervise a private approved runtime or explicitly attach to a compatible user-managed one, with analytics available when AI is offline. |

## Process and lifecycle

1. Acquire a per-user, data-root-bound single instance lock and authenticate the second-launch handoff. Open a splash showing actual initialization stages.
2. Resolve immutable binaries and a writable data root. Validate free space, path and expected schema versions. Open the private database cluster using a pinned PostgreSQL major version, restrictive ACLs and app-specific credentials. Check current revision and required checkpoint state through a private readiness path.
3. Launch exactly one API process. Have the child bind an OS-assigned loopback port and report port, version and readiness via an inherited authenticated channel. Pair native client with the expected TLS certificate. Do not discover trust by scanning ports. Keep readiness distinct from liveness and AI availability.
4. Use executable paths anchored in the verified install directory, controlled environment and no shell interpolation. Keep a Windows Job Object or equivalent for owned child processes and runners, and use a private graceful-stop command first. Avoid stopping pre-existing PostgreSQL or Ollama processes. Handle bounded restart, crash diagnostics and disk-full backoff without replaying destructive jobs.
5. When the app exits, stop admitting jobs, allow a bounded drain, release model residency, close the checkpoint pool and stop the owned DB cleanly. Persist durable state instead of holding the UI open indefinitely. Record redacted logs under the data root. Bind IPv4 loopback explicitly, cover IPv6 behavior in tests, and require zero inbound firewall rules.
6. Repair and upgrade use the installer plan and do not change the data root. Preserve native dependencies, migrations and app resource paths. Use signature verification and clean Defender/SmartScreen runs as release gates.

**NOT VERIFIED**. No frozen Windows backend, packaged Tauri origin, secure bridge, clean-machine installer, firewall behavior, or recovery on Windows restart was tested in this audit.
