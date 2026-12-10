"""Persist per-account AI token usage and cooldown."""

from alembic import op
import sqlalchemy as sa


revision = "af134abe7230"
down_revision = "e71b92af460c"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("model_tokens_used", sa.Integer(), nullable=False, server_default=sa.text("0")))
    op.add_column("users", sa.Column("model_cooldown_until", sa.DateTime(), nullable=True))


def downgrade() -> None:
    op.drop_column("users", "model_cooldown_until")
    op.drop_column("users", "model_tokens_used")
