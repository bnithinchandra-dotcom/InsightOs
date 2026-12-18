from __future__ import annotations

import os

import uvicorn

from app.main import app as fastapi_app


def main() -> int:
    host = os.environ.get("INSIGHTOS_WINDOWS_HOST", "127.0.0.1").strip() or "127.0.0.1"
    port_text = os.environ.get("INSIGHTOS_WINDOWS_PORT", "8000").strip()
    try:
        port = int(port_text)
    except ValueError:
        port = 8000
    if not 1024 <= port <= 65535:
        port = 8000
    uvicorn.run(
        fastapi_app,
        host=host,
        port=port,
        log_level=os.environ.get("INSIGHTOS_WINDOWS_LOG_LEVEL", "info"),
        access_log=True,
        timeout_keep_alive=5,
        timeout_graceful_shutdown=5,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
