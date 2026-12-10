from __future__ import annotations

import argparse
import os
from pathlib import Path

import uvicorn
from alembic import command
from alembic.config import Config

from app.local_paths import get_data_directory


BACKEND_DIRECTORY = Path(__file__).resolve().parents[1]


def prepare_local_runtime() -> None:
    os.environ["INSIGHTOS_RUNTIME"] = "desktop"
    get_data_directory()

    configuration = Config(str(BACKEND_DIRECTORY / "alembic.ini"))
    configuration.set_main_option(
        "script_location",
        str(BACKEND_DIRECTORY / "app" / "migrations"),
    )
    command.upgrade(configuration, "head")

    from app.storage_init import initialize_storage_buckets

    initialize_storage_buckets()


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the local InsightOS backend.")
    parser.add_argument(
        "--prepare-only",
        action="store_true",
        help="Apply local migrations and initialize storage without starting the API.",
    )
    arguments = parser.parse_args()

    prepare_local_runtime()
    if arguments.prepare_only:
        return

    port = int(os.getenv("INSIGHTOS_API_PORT", "8000"))
    if not 1 <= port <= 65535:
        raise ValueError("INSIGHTOS_API_PORT must be between 1 and 65535.")

    uvicorn.run(
        "app.main:app",
        host="127.0.0.1",
        port=port,
        log_level=os.getenv("LOG_LEVEL", "info").lower(),
    )


if __name__ == "__main__":
    main()
