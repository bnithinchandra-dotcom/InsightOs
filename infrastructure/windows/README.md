# InsightOS Windows Packaging

The implementation uses a staged per-user NSIS installer as the first Windows
installer technology. The application shell is the existing Vite frontend,
while the backend is packaged as a PyInstaller sidecar. PostgreSQL, Ollama,
models and application data remain separate from application binaries.

The clean-machine and destructive uninstallation gates are intentionally
separate from source packaging. This directory does not claim clean-machine
acceptance or successful third-party component provisioning.
