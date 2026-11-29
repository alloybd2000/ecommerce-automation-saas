"""Affiliate link conversion: the per-operator affiliate link cache, the post as it will
be published, and the "Converting…" acknowledgement.

Revision ID: 0010
Revises: 0009
Create Date: 2026-11-29
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0010"
down_revision: str | None = "0009"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("drafts", sa.Column("publishable_content", postgresql.JSONB(), nullable=True))
    op.add_column("drafts", sa.Column("ack_message_id", sa.BigInteger(), nullable=True))
    op.create_table(
        "affiliate_link_cache",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "user_id",
            sa.Uuid(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("product_key", sa.String(100), nullable=False),
        sa.Column("affiliate_url", sa.Text(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("user_id", "product_key"),
    )


def downgrade() -> None:
    op.drop_table("affiliate_link_cache")
    op.drop_column("drafts", "ack_message_id")
    op.drop_column("drafts", "publishable_content")
