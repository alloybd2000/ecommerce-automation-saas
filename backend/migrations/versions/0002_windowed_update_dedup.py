"""Recognise redelivered Telegram updates only within a time window.

Telegram reuses update IDs after a quiet week, so `drafts.source_update_id` being unique
forever could drop a genuinely new forward. Redelivery is now tracked in
`telegram_updates`, where a row older than the dedup window can be claimed afresh.

Revision ID: 0002
Revises: 0001
Create Date: 2026-11-27
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "telegram_updates",
        sa.Column("update_id", sa.BigInteger(), primary_key=True, autoincrement=False),
        sa.Column(
            "received_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("draft_id", sa.Uuid(), sa.ForeignKey("drafts.id", ondelete="SET NULL")),
    )
    op.execute(
        "INSERT INTO telegram_updates (update_id, received_at, draft_id) "
        "SELECT source_update_id, created_at, id FROM drafts"
    )
    op.drop_column("drafts", "source_update_id")


def downgrade() -> None:
    op.add_column("drafts", sa.Column("source_update_id", sa.BigInteger(), nullable=True))
    op.execute(
        "UPDATE drafts SET source_update_id = u.update_id "
        "FROM telegram_updates u WHERE u.draft_id = drafts.id"
    )
    op.drop_table("telegram_updates")
