"""Isolate streaming test history and track active budget reservations."""

import sqlalchemy as sa
from alembic import op

revision = "b42f20ce18a7"
down_revision = "af134abe7230"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("conversations", sa.Column("is_stream_test", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.add_column("users", sa.Column("model_stream_reservation_id", sa.String(32)))
    op.add_column("users", sa.Column("model_stream_reserved_until", sa.DateTime()))
    conversation = sa.table("conversations", sa.column("id", sa.Integer), sa.column("is_stream_test", sa.Boolean))
    message = sa.table("conversation_messages", sa.column("conversation_id", sa.Integer), sa.column("metadata_json", sa.JSON))
    workflow = sa.table("workflow_executions", sa.column("conversation_id", sa.Integer), sa.column("error_code", sa.String))
    marked = sa.select(message.c.conversation_id).where(message.c.metadata_json["stream_test"].as_boolean().is_(True))
    identified_failures = sa.select(workflow.c.conversation_id).where(
        workflow.c.error_code.in_(("stream_test_failed", "stream_test_cancelled")),
    )
    identified_by_scope = sa.select(workflow.c.conversation_id).where(sa.false())
    inspector = sa.inspect(op.get_bind())
    workflow_columns = {column["name"] for column in inspector.get_columns("workflow_executions")}
    if "source_scope" in workflow_columns:
        scoped_workflow = sa.table(
            "workflow_executions",
            sa.column("conversation_id", sa.Integer),
            sa.column("source_scope", sa.JSON),
        )
        identified_by_scope = sa.select(scoped_workflow.c.conversation_id).where(
            scoped_workflow.c.source_scope["stream_test"].as_boolean().is_(True),
        )
    op.execute(conversation.update().where(
        sa.or_(
            conversation.c.id.in_(marked),
            conversation.c.id.in_(identified_failures),
            conversation.c.id.in_(identified_by_scope),
        ),
    ).values(is_stream_test=True))


def downgrade():
    connection = op.get_bind()
    protected = connection.execute(sa.text(
        "SELECT 1 FROM conversations WHERE is_stream_test = true "
        "UNION ALL SELECT 1 FROM users WHERE model_stream_reservation_id IS NOT NULL LIMIT 1"
    )).first()
    if protected:
        raise RuntimeError("Downgrade would remove stream-test isolation or active reservation state.")
    op.drop_column("users", "model_stream_reserved_until")
    op.drop_column("users", "model_stream_reservation_id")
    op.drop_column("conversations", "is_stream_test")
