"""Where the algae is: the bloom extent of each assessment (share of scored water at or above the
WHO alert levels) and its per-pixel map (app.services.bloom), as one JSON column.
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision: str = "0019_session_bloom"
down_revision: str | None = "0018_lab_samples"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("monitoring_sessions") as batch:
        batch.add_column(sa.Column("bloom", sa.JSON(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("monitoring_sessions") as batch:
        batch.drop_column("bloom")
