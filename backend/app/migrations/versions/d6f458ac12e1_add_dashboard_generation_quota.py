"""Persist dashboard-generation quota attempts per account."""

from alembic import op
import sqlalchemy as sa


revision = "d6f458ac12e1"
down_revision = "c21c0f1e2a73"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column("dashboard_cooldown_until", sa.DateTime(), nullable=True),
    )
    op.create_table(
        "dashboard_generations",
        sa.Column("id", sa.String(length=32), nullable=False),
        sa.Column("owner_user_id", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("reserved_until", sa.DateTime(), nullable=True),
        sa.Column("completed_at", sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(["owner_user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_dashboard_generations_owner_user_id",
        "dashboard_generations",
        ["owner_user_id"],
    )
    op.create_index(
        "ix_dashboard_generations_owner_status_completed",
        "dashboard_generations",
        ["owner_user_id", "status", "completed_at"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_dashboard_generations_owner_status_completed",
        table_name="dashboard_generations",
    )
    op.drop_index(
        "ix_dashboard_generations_owner_user_id",
        table_name="dashboard_generations",
    )
    op.drop_table("dashboard_generations")
    op.drop_column("users", "dashboard_cooldown_until")
