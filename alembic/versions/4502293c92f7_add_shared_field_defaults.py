"""add shared field defaults.

Revision ID: 4502293c92f7
Revises: 5b4bc14fc096
Create Date: 2026-12-11 02:04:50.103840
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "4502293c92f7"
down_revision: str | Sequence[str] | None = "5b4bc14fc096"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "fields", sa.Column("default_config", postgresql.JSONB(), nullable=True)
    )
    op.execute(
        sa.text("""
        UPDATE fields AS f SET default_config = '{"value": null}'::jsonb
        WHERE EXISTS (
            SELECT 1 FROM questionnaire_fields q
            WHERE q.field_id = f.id AND q.deleted_at IS NULL
        )
        AND NOT EXISTS (
            SELECT 1 FROM questionnaire_fields q
            WHERE q.field_id = f.id AND q.deleted_at IS NULL
              AND (q.is_required OR q.role = 'day_state')
        )
    """)
    )


def downgrade() -> None:
    op.drop_column("fields", "default_config")
