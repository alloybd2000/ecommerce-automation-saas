"""Listener pickups, and drafts' listened channel (sprint 2 ticket 04).

Revision ID: 0015
Revises: 0014
Create Date: 2026-12-04
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision: str = "0015"
down_revision: str | None = "0014"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "listener_pickups",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column(
            "listened_channel_id",
            sa.Uuid(),
            sa.ForeignKey("listened_channels.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("chat_id", sa.BigInteger(), nullable=False),
        sa.Column("message_id", sa.BigInteger(), nullable=False),
        sa.Column("message_ids", JSONB(), nullable=False),
        sa.Column("origin_date", sa.BigInteger(), nullable=False),
        sa.Column("forwarded_message_ids", JSONB(), server_default="[]", nullable=False),
        sa.Column(
            "picked_up_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "attempted_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("matched", sa.Integer(), server_default="0", nullable=False),
        sa.UniqueConstraint("user_id", "chat_id", "message_id"),
    )
    op.create_index("ix_listener_pickups_user_id", "listener_pickups", ["user_id"])
    op.create_index("ix_listener_pickups_picked_up_at", "listener_pickups", ["picked_up_at"])
    op.add_column(
        "drafts",
        sa.Column(
            "listened_channel_id",
            sa.Uuid(),
            sa.ForeignKey("listened_channels.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )


def downgrade() -> None:
    op.drop_column("drafts", "listened_channel_id")
    op.drop_index("ix_listener_pickups_picked_up_at", table_name="listener_pickups")
    op.drop_index("ix_listener_pickups_user_id", table_name="listener_pickups")
    op.drop_table("listener_pickups")
