"""Add per-bot Telegram operator allowlists.

The initial migration creates current metadata on fresh databases, so this
migration checks the live schema and is safe for both fresh and older installs.
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy import inspect

revision = "0002_bot_admin_allowlist"
down_revision = "0001_initial"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    columns = {column["name"] for column in inspect(bind).get_columns("bot_credentials")}
    if "allowed_telegram_ids" not in columns:
        op.add_column(
            "bot_credentials",
            sa.Column("allowed_telegram_ids", sa.Text(), nullable=False, server_default="[]"),
        )


def downgrade():
    bind = op.get_bind()
    columns = {column["name"] for column in inspect(bind).get_columns("bot_credentials")}
    if "allowed_telegram_ids" in columns:
        op.drop_column("bot_credentials", "allowed_telegram_ids")
