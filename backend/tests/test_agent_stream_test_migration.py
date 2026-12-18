"""Exercise the isolated-stream revision against scratch SQLite only."""

import importlib

import pytest
import sqlalchemy as sa
from alembic.migration import MigrationContext
from alembic.operations import Operations

from app.agent.account_budget import bound_stream_db_waits

revision = importlib.import_module("app.migrations.versions.b42f20ce18a7_isolate_stream_test_conversations")


@pytest.fixture
def scratch_schema():
    engine = sa.create_engine("sqlite://")
    with engine.begin() as connection:
        connection.exec_driver_sql("CREATE TABLE conversations (id INTEGER PRIMARY KEY)")
        connection.exec_driver_sql("CREATE TABLE users (id INTEGER PRIMARY KEY)")
        connection.exec_driver_sql("CREATE TABLE conversation_messages (conversation_id INTEGER, metadata_json JSON)")
        connection.exec_driver_sql(
            "CREATE TABLE workflow_executions "
            "(conversation_id INTEGER, error_code VARCHAR, source_scope JSON)"
        )
        yield connection
    engine.dispose()


def test_revision_isolates_identifiable_history_and_preserves_ordinary_defaults(scratch_schema):
    conn = scratch_schema
    conn.exec_driver_sql("INSERT INTO conversations (id) VALUES (1), (2), (3), (4), (6)")
    conn.exec_driver_sql("INSERT INTO conversation_messages VALUES (?, ?)", (2, '{"stream_test": true}'))
    conn.exec_driver_sql("INSERT INTO conversation_messages VALUES (?, ?)", (4, '{"stream_test": false}'))
    conn.exec_driver_sql(
        "INSERT INTO workflow_executions VALUES (3, 'stream_test_cancelled', NULL)"
    )
    conn.exec_driver_sql(
        "INSERT INTO workflow_executions VALUES (?, NULL, ?)",
        (6, '{"stream_test": true}'),
    )
    conn.exec_driver_sql("INSERT INTO users (id) VALUES (1)")
    with Operations.context(MigrationContext.configure(conn)):
        revision.upgrade()
        conn.exec_driver_sql("INSERT INTO conversations (id) VALUES (5)")
        assert conn.exec_driver_sql("SELECT id, is_stream_test FROM conversations ORDER BY id").all() == [
            (1, 0), (2, 1), (3, 1), (4, 0), (5, 0), (6, 1),
        ]
        assert conn.exec_driver_sql(
            "SELECT model_stream_reservation_id, model_stream_reserved_until FROM users",
        ).one() == (None, None)
        with pytest.raises(RuntimeError, match="remove stream-test isolation"):
            revision.downgrade()


def test_revision_downgrades_clean_schema_and_guards_reservations(scratch_schema):
    conn = scratch_schema
    with Operations.context(MigrationContext.configure(conn)):
        revision.upgrade()
        conn.exec_driver_sql("INSERT INTO users (id, model_stream_reservation_id) VALUES (1, 'reserved')")
        with pytest.raises(RuntimeError, match="active reservation state"):
            revision.downgrade()
        conn.exec_driver_sql("UPDATE users SET model_stream_reservation_id = NULL")
        revision.downgrade()
    inspector = sa.inspect(conn)
    for table in ("users", "conversations"):
        assert [column["name"] for column in inspector.get_columns(table)] == ["id"]


def test_postgresql_contention_limits_are_transaction_local():
    from unittest.mock import Mock

    session = Mock()
    session.get_bind.return_value.dialect.name = "postgresql"
    bound_stream_db_waits(session)
    assert [str(call.args[0]) for call in session.execute.call_args_list] == [
        "SET LOCAL lock_timeout = '5s'",
        "SET LOCAL statement_timeout = '315s'",
    ]
