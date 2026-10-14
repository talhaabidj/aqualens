"""Flag water bodies that supply drinking water.

Strictly additive and reversible: existing rows default to false.
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision: str = "0009_drinking_water_source"
down_revision: str | None = "0008_watch_subscriptions"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "water_bodies",
        sa.Column(
            "drinking_water_source", sa.Boolean(), nullable=False, server_default=sa.false()
        ),
    )


def downgrade() -> None:
    op.drop_column("water_bodies", "drinking_water_source")
