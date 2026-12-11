"""Persist the day filling mode and its independent question order.

Revision ID: d76f8e98f921
Revises: 4502293c92f7
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "d76f8e98f921"
down_revision: str | Sequence[str] | None = "4502293c92f7"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column(
            "sequential_day", sa.Boolean(), nullable=False, server_default=sa.false()
        ),
    )
    op.add_column(
        "users",
        sa.Column(
            "day_question_order",
            postgresql.JSONB(),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
    )
    op.execute(
        sa.text("""
        UPDATE users AS u SET day_question_order = COALESCE((
            SELECT jsonb_agg(qf.field_id::text ORDER BY qf.sort_order)
            FROM questionnaires AS q
            JOIN questionnaire_fields AS qf ON qf.questionnaire_id = q.id
            WHERE q.user_id = u.id AND q.kind = 'day'
        ), '[]'::jsonb)
    """)
    )


def downgrade() -> None:
    op.drop_column("users", "day_question_order")
    op.drop_column("users", "sequential_day")
