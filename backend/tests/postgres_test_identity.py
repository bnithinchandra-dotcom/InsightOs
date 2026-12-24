"""Require a runner-created database before opening any writable fixture."""
import os
import re

import psycopg
from psycopg.conninfo import conninfo_to_dict


def require_disposable_database(dsn: str) -> str:
    nonce = os.getenv("INSIGHTOS_TEST_POSTGRES_NONCE", "")
    options = conninfo_to_dict(dsn)
    if (
        not re.fullmatch(r"[a-f0-9]{32}", nonce)
        or options.get("dbname") != f"insightos_test_{nonce}"
        or options.get("user") != f"test_{nonce}"
        or options.get("host") != "127.0.0.1"
        or set(options) != {"host", "port", "dbname", "user", "password"}
    ):
        raise RuntimeError("Use the disposable PostgreSQL test runner.")
    with psycopg.connect(dsn, connect_timeout=5) as connection:
        connection.read_only = True
        identity = connection.execute(
            "SELECT current_database(), current_user, "
            "shobj_description(oid, 'pg_database') FROM pg_database "
            "WHERE datname = current_database()"
        ).fetchone()
    if identity != (options["dbname"], options["user"], f"insightos-disposable:{nonce}"):
        raise RuntimeError("PostgreSQL disposable database identity check failed.")
    return dsn
