"""The auto-publish limit: its setting, and the events it counts (sprint 2 ticket 09).

Revision ID: 0019
Revises: 0018
Create Date: 2026-12-04
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0019"
down_revision: str | None = "0018"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "publishing_settings",
        sa.Column("auto_publish_limit", sa.Integer(), server_default="200", nullable=True),
    )
    op.create_table(
        "auto_publish_events",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_auto_publish_events_user_at", "auto_publish_events", ["user_id", "at"])
    op.add_column("drafts", sa.Column("review_note", sa.String(255), nullable=True))


def downgrade() -> None:
    op.drop_column("drafts", "review_note")
    op.drop_table("auto_publish_events")
    op.drop_column("publishing_settings", "auto_publish_limit")
