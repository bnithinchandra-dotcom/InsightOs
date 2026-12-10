from __future__ import annotations

import os
from pathlib import Path


def is_desktop_runtime() -> bool:
    return os.getenv("INSIGHTOS_RUNTIME", "").strip().casefold() == "desktop"


def get_data_directory() -> Path:
    configured = os.getenv("INSIGHTOS_DATA_DIR", "").strip()
    if configured:
        directory = Path(configured).expanduser()
    elif os.name == "nt":
        local_app_data = os.getenv("LOCALAPPDATA")
        base = Path(local_app_data) if local_app_data else Path.home() / "AppData" / "Local"
        directory = base / "InsightOS"
    elif os.name == "darwin":
        directory = Path.home() / "Library" / "Application Support" / "InsightOS"
    else:
        data_home = os.getenv("XDG_DATA_HOME")
        base = Path(data_home) if data_home else Path.home() / ".local" / "share"
        directory = base / "InsightOS"

    directory = directory.resolve()
    directory.mkdir(parents=True, exist_ok=True)
    return directory
