"""Held drafts: a draft has no review chat until it is posted (it is held while the
operator has no usable master channel), and the operator is alerted once per outage
(ADR-0006).

Revision ID: 0023
Revises: 0022
Create Date: 2026-12-05
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0023"
down_revision: str | None = "0022"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.alter_column("drafts", "review_chat_id", nullable=True)
    op.add_column(
        "users",
        sa.Column("master_channel_alerted_at", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("users", "master_channel_alerted_at")
    op.execute("UPDATE drafts SET review_chat_id = operator_chat_id WHERE review_chat_id IS NULL")
    op.alter_column("drafts", "review_chat_id", nullable=False)
