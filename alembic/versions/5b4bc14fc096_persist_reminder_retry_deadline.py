"""persist reminder retry deadline.

Revision ID: 5b4bc14fc096
Revises: c4f3e8b2a1d7
Create Date: 2026-12-11 01:29:44.295750
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "5b4bc14fc096"
down_revision: str | Sequence[str] | None = "c4f3e8b2a1d7"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "notification_deliveries",
        sa.Column("retry_not_before", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("notification_deliveries", "retry_not_before")
