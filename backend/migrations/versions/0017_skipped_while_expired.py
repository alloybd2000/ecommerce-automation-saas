"""Merchant connections' count of listened posts skipped while expired (sprint 2
ticket 07).

Revision ID: 0017
Revises: 0016
Create Date: 2026-12-04
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0017"
down_revision: str | None = "0016"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "merchant_connections",
        sa.Column("skipped_while_expired", sa.Integer(), server_default="0", nullable=False),
    )


def downgrade() -> None:
    op.drop_column("merchant_connections", "skipped_while_expired")
