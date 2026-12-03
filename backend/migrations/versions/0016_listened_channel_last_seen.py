"""Listened channels' last seen message, for catch-up after downtime (sprint 2 ticket 06).

Revision ID: 0016
Revises: 0015
Create Date: 2026-12-04
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0016"
down_revision: str | None = "0015"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "listened_channels", sa.Column("last_seen_message_id", sa.BigInteger(), nullable=True)
    )


def downgrade() -> None:
    op.drop_column("listened_channels", "last_seen_message_id")
