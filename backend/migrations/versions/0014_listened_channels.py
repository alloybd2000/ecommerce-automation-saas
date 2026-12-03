"""Listened channels (sprint 2 ticket 03): master channels the operator has switched
listening on for, with their approval mode.

Revision ID: 0014
Revises: 0013
Create Date: 2026-12-04
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0014"
down_revision: str | None = "0013"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "listened_channels",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("chat_id", sa.BigInteger(), nullable=False),
        sa.Column("title", sa.String(255), nullable=False),
        sa.Column("username", sa.String(64), nullable=True),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("listening", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("approval_mode", sa.String(32), server_default="manual", nullable=False),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.UniqueConstraint("user_id", "chat_id"),
    )
    op.create_index("ix_listened_channels_user_id", "listened_channels", ["user_id"])


def downgrade() -> None:
    op.drop_index("ix_listened_channels_user_id", table_name="listened_channels")
    op.drop_table("listened_channels")
