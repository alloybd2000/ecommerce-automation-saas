"""Merchant connection expiry: when a connection was last checked and found expired, the
alert sent for that expiry, and a history of how long connections lasted.

Revision ID: 0011
Revises: 0010
Create Date: 2026-11-29
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0011"
down_revision: str | None = "0010"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    for column in ("last_checked_at", "expired_at", "alerted_at"):
        op.add_column(
            "merchant_connections",
            sa.Column(column, sa.DateTime(timezone=True), nullable=True),
        )
    op.create_table(
        "connection_expiries",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "user_id",
            sa.Uuid(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
            index=True,
        ),
        sa.Column("merchant", sa.String(32), nullable=False),
        sa.Column("connected_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expired_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("connection_expiries")
    for column in ("alerted_at", "expired_at", "last_checked_at"):
        op.drop_column("merchant_connections", column)
