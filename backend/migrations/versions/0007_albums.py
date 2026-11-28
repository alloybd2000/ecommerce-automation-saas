"""Albums: drafts collect the parts of a forwarded media group.

Revision ID: 0007
Revises: 0006
Create Date: 2026-11-28
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0007"
down_revision: str | None = "0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("drafts", sa.Column("media_group_id", sa.String(64), nullable=True))
    op.add_column(
        "drafts",
        sa.Column("album_parts", postgresql.JSONB(), server_default="[]", nullable=False),
    )
    op.add_column("drafts", sa.Column("last_part_at", sa.DateTime(timezone=True), nullable=True))
    op.create_index(
        "uq_drafts_collecting_album",
        "drafts",
        ["user_id", "media_group_id"],
        unique=True,
        postgresql_where=sa.text("status = 'collecting'"),
    )


def downgrade() -> None:
    op.drop_index("uq_drafts_collecting_album", table_name="drafts")
    op.drop_column("drafts", "last_part_at")
    op.drop_column("drafts", "album_parts")
    op.drop_column("drafts", "media_group_id")
