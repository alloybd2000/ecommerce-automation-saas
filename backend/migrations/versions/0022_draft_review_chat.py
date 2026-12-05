"""The chat a draft's post and review summary are in: the operator's master channel, or
the operator chat for drafts from before there was one (ADR-0006).

Revision ID: 0022
Revises: 0021
Create Date: 2026-12-05
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0022"
down_revision: str | None = "0021"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("drafts", sa.Column("review_chat_id", sa.BigInteger(), nullable=True))
    # Every draft so far was shown in the operator chat.
    op.execute("UPDATE drafts SET review_chat_id = operator_chat_id")
    op.alter_column("drafts", "review_chat_id", nullable=False)


def downgrade() -> None:
    op.drop_column("drafts", "review_chat_id")
