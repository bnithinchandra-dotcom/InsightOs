"""Add authenticated sessions and persist conversation ownership."""

from alembic import op
import sqlalchemy as sa

revision = "e71b92af460c"
down_revision = "d4b8e3f21a67"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("password_hash", sa.String(255), nullable=True))
    op.add_column("users", sa.Column("disabled", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.create_table(
        "auth_sessions",
        sa.Column("token_digest", sa.String(64), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("expires_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_auth_sessions_expires_at", "auth_sessions", ["expires_at"])
    op.create_index("ix_auth_sessions_user_id", "auth_sessions", ["user_id"])
    with op.batch_alter_table("conversations") as batch_op:
        batch_op.add_column(sa.Column("owner_user_id", sa.Integer(), nullable=True))
        batch_op.create_foreign_key(
            "fk_conversations_owner",
            "users",
            ["owner_user_id"],
            ["id"],
        )
        batch_op.create_index("ix_conversations_owner_user_id", ["owner_user_id"])

    # Backfill only where parent ownership agrees. Leave unscoped or conflicting rows private.
    op.execute("""
        WITH candidates AS (
            SELECT c.id, COALESCE(p.user_id, dp.user_id) AS owner_id
            FROM conversations c
            LEFT JOIN projects p ON p.id = c.project_id
            LEFT JOIN datasets d ON d.id = c.dataset_id
            LEFT JOIN projects dp ON dp.id = d.project_id
            WHERE (p.user_id IS NULL OR dp.user_id IS NULL OR p.user_id = dp.user_id)
        )
        UPDATE conversations AS c
        SET owner_user_id = candidates.owner_id
        FROM candidates
        WHERE c.id = candidates.id
          AND candidates.owner_id IS NOT NULL
          AND NOT EXISTS (
              SELECT 1 FROM workflow_executions w
              WHERE w.conversation_id = c.id AND w.owner_user_id <> candidates.owner_id
          )
    """)


def downgrade() -> None:
    op.drop_index("ix_conversations_owner_user_id", table_name="conversations")
    op.drop_constraint("fk_conversations_owner", "conversations", type_="foreignkey")
    op.drop_column("conversations", "owner_user_id")
    op.drop_table("auth_sessions")
    op.drop_column("users", "disabled")
    op.drop_column("users", "password_hash")
