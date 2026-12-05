"""Duplicates: the products of recent posts, and the mark on a draft that is a Duplicate
(ADR-0008).

Revision ID: 0025
Revises: 0024
Create Date: 2026-12-06
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0025"
down_revision: str | None = "0024"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "remembered_posts",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("fingerprint", sa.String(64), nullable=False),
        sa.Column(
            "draft_id", sa.Uuid(), sa.ForeignKey("drafts.id", ondelete="SET NULL"), nullable=True
        ),
        sa.Column("source", sa.String(255), nullable=True),
        sa.Column("arrived_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("outcome", sa.String(32), server_default="waiting", nullable=False),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index(
        "ix_remembered_posts_user_fingerprint",
        "remembered_posts",
        ["user_id", "fingerprint", "arrived_at"],
    )
    op.create_index("ix_remembered_posts_draft_id", "remembered_posts", ["draft_id"])
    op.add_column(
        "drafts",
        sa.Column("duplicate", sa.Boolean(), server_default=sa.false(), nullable=False),
    )


def downgrade() -> None:
    op.drop_column("drafts", "duplicate")
    op.drop_table("remembered_posts")
