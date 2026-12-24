"""Run durable workflow integration tests in a fresh PostgreSQL 16 container."""
import os
from pathlib import Path
import secrets
import subprocess
import sys
import time
from uuid import uuid4


def docker(*args, **kwargs):
    return subprocess.run(["docker", *args], check=True, text=True, **kwargs)


def main():
    backend = Path(__file__).resolve().parents[1]
    nonce = uuid4().hex
    database = f"insightos_test_{nonce}"
    user = f"test_{nonce}"
    password = secrets.token_hex(32)
    container = docker(
        "run", "--detach", "--rm", "--pull=never",
        "--name", f"insightos-disposable-{nonce}",
        "--tmpfs", "/var/lib/postgresql/data",
        "--publish", "127.0.0.1::5432",
        "--env", f"POSTGRES_DB={database}", "--env", f"POSTGRES_USER={user}",
        "--env", "POSTGRES_PASSWORD", "postgres:16",
        capture_output=True, env={**os.environ, "POSTGRES_PASSWORD": password},
    ).stdout.strip()
    try:
        for _ in range(45):
            probe = subprocess.run(
                ["docker", "exec", container, "pg_isready", "-h", "127.0.0.1",
                 "-U", user, "-d", database], capture_output=True, timeout=5,
            )
            if probe.returncode == 0:
                break
            time.sleep(1)
        else:
            raise RuntimeError("Disposable PostgreSQL did not become ready.")
        docker("exec", container, "psql", "-X", "-v", "ON_ERROR_STOP=1", "-U", user,
               "-d", database, "-c",
               f"COMMENT ON DATABASE {database} IS 'insightos-disposable:{nonce}'")
        port = docker("port", container, "5432/tcp", capture_output=True).stdout.strip().rsplit(":", 1)[1]
        dsn = f"postgresql://{user}:{password}@127.0.0.1:{port}/{database}"
        env = {**os.environ, "DATABASE_URL": dsn.replace("postgresql://", "postgresql+psycopg://", 1),
               "INSIGHTOS_TEST_POSTGRES_DSN": dsn, "INSIGHTOS_TEST_POSTGRES_NONCE": nonce}
        subprocess.run(
            [sys.executable, "-c", "import os; from tests.postgres_test_identity import "
             "require_disposable_database; require_disposable_database(os.environ['INSIGHTOS_TEST_POSTGRES_DSN'])"],
            cwd=backend, env=env, check=True,
        )
        subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"],
                       cwd=backend, env=env, check=True)
        return subprocess.run(
            [sys.executable, "-m", "pytest", "-q", "--tb=short",
             "backend/tests/test_request_admission_postgres.py",
             "backend/tests/test_langgraph_postgres_integration.py"],
            cwd=backend.parent, env=env,
        ).returncode
    finally:
        docker("stop", container, capture_output=True)


if __name__ == "__main__":
    sys.exit(main())
