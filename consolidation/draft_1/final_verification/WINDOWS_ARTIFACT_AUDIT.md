# Windows Artifact Audit

## Result

The latest source timeout/provider changes are not verified inside the distributed frozen backend. The available frozen payload predates the latest source timestamps and no NSIS installer is present.

## Artifact evidence

| Artifact | Timestamp | SHA256 |
|---|---|---|
| `build/insightos-backend/InsightOS-Backend.exe` | 2026-12-17 23:51:33 | `2AAE1D6C3032C8356690A372176C01A37D8949370A0550B5AB3C4D1E71355263` |
| `dist/InsightOS-Backend.exe` | 2026-12-17 22:27:13 | `BE1D7166B3C8C98315FCEB5FEB8A55BE5097815B1E75DE6F9488515CBE9EB16` |

Key current source timestamps:

- `backend/app/agent/config.py`: 2026-12-18 00:07:47
- `backend/app/windows_launcher.py`: 2026-12-18 00:16:24
- `frontend/vite.config.js`: 2026-12-18 00:04:34
- `backend/app/main.py`: 2026-12-18 00:04:50

The PyInstaller and frozen backend timestamps are earlier than these source modifications, so provenance is stale.

No `InsightOS-Setup-*.exe` exists under `dist/` or the workspace.

## Build scripts

- `build.ps1` builds the frontend, installs PyInstaller and runs `insightos-backend.spec`.
- `insightos-backend.spec` includes migrations and the frontend dist.
- `insightos.nsi` packages `dist/InsightOS-Backend/*.*` into an installer.
- `component_manifest.json` contains no component inventory.
- `uninstall.py` implements explicit complete removal modes.

## Acceptance limitations

All installer/install acceptance items are NOT VERIFIED:

- Clean Windows installation
- Automatic dependency provisioning
- PostgreSQL/Ollama detection
- Existing four-model provisioning
- Database migrations
- Application launch
- Upgrade
- Rollback
- Standard uninstall
- Complete uninstall confirmation
- User-data preservation
- Third-party software preservation

No clean-machine test or destructive uninstall test was performed.

## Required rebuild

Rebuild from the final source, run the frozen health check, migrate an isolated or disposable database, rebuild the NSIS installer, and record final hashes. Do not rebuild against stale frontend/dist or stale backend payload.
