from os import getenv

from sqlalchemy import create_engine, event
from sqlalchemy.engine import URL
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from app.local_paths import get_data_directory, is_desktop_runtime


if is_desktop_runtime():
    DEFAULT_DATABASE_URL = str(
        URL.create(
            "sqlite",
            database=str(get_data_directory() / "insightos.sqlite3"),
        )
    )
else:
    DEFAULT_DATABASE_URL = (
        "postgresql+psycopg://"
        f"{getenv('POSTGRES_USER', 'insightos')}:{getenv('POSTGRES_PASSWORD', 'change_me')}@"
        f"{getenv('POSTGRES_HOST', 'postgres')}:{getenv('POSTGRES_PORT', '5432')}/"
        f"{getenv('POSTGRES_DB', 'insightos')}"
    )


def get_database_url() -> str:
    return getenv("DATABASE_URL", DEFAULT_DATABASE_URL)


DATABASE_URL = get_database_url()

engine_options = {"pool_pre_ping": True}
if DATABASE_URL.startswith("sqlite"):
    engine_options["connect_args"] = {"check_same_thread": False, "timeout": 330}

engine = create_engine(DATABASE_URL, **engine_options)

if engine.dialect.name == "sqlite":
    @event.listens_for(engine, "connect")
    def _configure_sqlite_connection(connection, _record):
        cursor = connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.execute("PRAGMA busy_timeout=330000")
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.close()

SessionLocal = sessionmaker(
    bind=engine,
    autoflush=False,
    autocommit=False,
)


class Base(DeclarativeBase):
    pass