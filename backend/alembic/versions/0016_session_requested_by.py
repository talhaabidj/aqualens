"""Who started an assessment: the operator, an organisation's API key, or anonymous (NULL).

The daily Gemini budget for public runs (app.services.ai_budget) does not apply to the first two.
Existing assessments are anonymous.
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision: str = "0016_session_requested_by"
down_revision: str | None = "0015_index_value_unknown"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("monitoring_sessions") as batch:
        batch.add_column(sa.Column("requested_by", sa.String(length=20), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("monitoring_sessions") as batch:
        batch.drop_column("requested_by")
