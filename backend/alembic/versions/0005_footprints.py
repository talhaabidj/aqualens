"""Measured carbon, energy and water receipt per assessment.

Strictly additive and reversible.
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision: str = "0005_footprints"
down_revision: str | None = "0004_restatements"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "assessment_footprints",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column(
            "session_id",
            sa.Uuid(),
            sa.ForeignKey("monitoring_sessions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("co2e_g", sa.Float(), nullable=False),
        sa.Column("energy_wh", sa.Float(), nullable=False),
        sa.Column("water_ml", sa.Float(), nullable=False),
        sa.Column("region", sa.String(40), nullable=False),
        sa.Column("method_version", sa.String(20), nullable=False),
        sa.Column("receipt", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_assessment_footprints_session_id", "assessment_footprints", ["session_id"], unique=True
    )
    op.create_index("ix_assessment_footprints_id", "assessment_footprints", ["id"])


def downgrade() -> None:
    op.drop_index("ix_assessment_footprints_id", table_name="assessment_footprints")
    op.drop_index("ix_assessment_footprints_session_id", table_name="assessment_footprints")
    op.drop_table("assessment_footprints")
