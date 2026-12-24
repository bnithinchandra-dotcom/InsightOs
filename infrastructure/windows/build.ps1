$ErrorActionPreference = "Stop"
Set-Location (Resolve-Path "$PSScriptRoot\..\..")

npm --prefix frontend run build
& ".\.venv\Scripts\python.exe" -m pip install pyinstaller
& ".\.venv\Scripts\python.exe" -m PyInstaller infrastructure\windows\insightos-backend.spec --noconfirm --clean
