"""The duplicate window as a publishing setting (ADR-0008).

Revision ID: 0026
Revises: 0025
Create Date: 2026-12-06
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0026"
down_revision: str | None = "0025"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "publishing_settings",
        sa.Column("duplicate_window_hours", sa.Integer(), server_default="24", nullable=True),
    )


def downgrade() -> None:
    op.drop_column("publishing_settings", "duplicate_window_hours")
