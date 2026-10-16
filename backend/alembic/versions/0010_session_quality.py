"""Store how well the satellite saw the water (confidence) on each assessment.

Strictly additive and reversible: existing rows get NULL until they are restated.
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision: str = "0010_session_quality"
down_revision: str | None = "0009_drinking_water_source"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("monitoring_sessions", sa.Column("quality", sa.JSON(), nullable=True))


def downgrade() -> None:
    op.drop_column("monitoring_sessions", "quality")
