"""Index active events for date lookups.

Revision ID: f4a31b0d7c92
Revises: d76f8e98f921
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "f4a31b0d7c92"
down_revision: str | Sequence[str] | None = "d76f8e98f921"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_index(
        "events_user_occurred_active_idx",
        "events",
        ["user_id", "occurred_at"],
        postgresql_where=sa.text("deleted_at IS NULL"),
    )


def downgrade() -> None:
    op.drop_index("events_user_occurred_active_idx", table_name="events")
