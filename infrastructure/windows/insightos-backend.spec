# -*- mode: python ; coding: utf-8 -*-

from pathlib import Path

project = Path(SPECPATH).resolve().parents[1]
backend = project / "backend"

a = Analysis(
    [str(backend / "app" / "windows_launcher.py")],
    pathex=[str(backend)],
    binaries=[],
    datas=[
        (str(backend / "app" / "migrations"), "app/migrations"),
        (str(project / "frontend" / "dist"), "frontend/dist"),
    ],
    hiddenimports=["uvicorn", "psycopg", "langgraph", "langgraph.checkpoint.postgres"],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="InsightOS-Backend",
    debug=False,
    strip=False,
    upx=False,
    console=True,
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name="InsightOS-Backend",
)
