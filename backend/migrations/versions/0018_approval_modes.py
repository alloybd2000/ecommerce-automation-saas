"""Publishing settings (manual-forward approval mode, catch-up window), and drafts'
approval mode (sprint 2 ticket 08).

Revision ID: 0018
Revises: 0017
Create Date: 2026-12-04
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0018"
down_revision: str | None = "0017"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "publishing_settings",
        sa.Column(
            "user_id",
            sa.Uuid(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column(
            "manual_forward_approval_mode",
            sa.String(32),
            server_default="manual",
            nullable=False,
        ),
        sa.Column("catch_up_minutes", sa.Integer(), server_default="30", nullable=False),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
    )
    op.add_column(
        "drafts",
        sa.Column("approval_mode", sa.String(32), server_default="manual", nullable=False),
    )
    op.add_column("drafts", sa.Column("auto_published_from", sa.String(255), nullable=True))


def downgrade() -> None:
    op.drop_column("drafts", "auto_published_from")
    op.drop_column("drafts", "approval_mode")
    op.drop_table("publishing_settings")
