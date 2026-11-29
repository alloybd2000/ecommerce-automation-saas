"""Link results: what the link pipeline made of each link in a draft.

Revision ID: 0008
Revises: 0007
Create Date: 2026-11-29
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0008"
down_revision: str | None = "0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("drafts", sa.Column("processed_content", postgresql.JSONB(), nullable=True))
    op.create_table(
        "link_results",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "draft_id",
            sa.Uuid(),
            sa.ForeignKey("drafts.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("location", postgresql.JSONB(), nullable=False),
        sa.Column("original_url", sa.Text(), nullable=False),
        sa.Column("resolved_url", sa.Text(), nullable=True),
        sa.Column("merchant", sa.String(32), nullable=True),
        sa.Column("product_key", sa.String(100), nullable=True),
        sa.Column("clean_url", sa.Text(), nullable=True),
        sa.Column("affiliate_url", sa.Text(), nullable=True),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column("error", sa.Text(), nullable=True),
        sa.UniqueConstraint("draft_id", "position"),
    )


def downgrade() -> None:
    op.drop_table("link_results")
    op.drop_column("drafts", "processed_content")
