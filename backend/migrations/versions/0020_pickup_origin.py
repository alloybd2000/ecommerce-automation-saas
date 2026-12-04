"""A pickup's origin as the bot sees it: a repost keeps its first origin (bug fix).

Revision ID: 0020
Revises: 0019
Create Date: 2026-12-05
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0020"
down_revision: str | None = "0019"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("listener_pickups", sa.Column("origin_chat_id", sa.BigInteger(), nullable=True))
    op.add_column(
        "listener_pickups",
        sa.Column("origin_message_ids", postgresql.JSONB(), nullable=True),
    )
    # Pickups before this were all taken as the channel's own post (a group's: a date).
    op.execute(
        """
        UPDATE listener_pickups AS p
        SET origin_chat_id = p.chat_id, origin_message_ids = p.message_ids
        FROM listened_channels AS c
        WHERE c.id = p.listened_channel_id AND c.kind = 'channel'
        """
    )


def downgrade() -> None:
    op.drop_column("listener_pickups", "origin_message_ids")
    op.drop_column("listener_pickups", "origin_chat_id")
