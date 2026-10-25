"""Lab samples a utility puts beside the satellite series: chlorophyll-a measured in a laboratory
at a water body on a date, so the product can show where the satellite agreed with the lab and
where it did not (app.services.lab_samples).
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision: str = "0018_lab_samples"
down_revision: str | None = "0016_session_requested_by"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "lab_samples",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "water_body_id",
            sa.Uuid(),
            sa.ForeignKey("water_bodies.id", ondelete="CASCADE"),
            nullable=False,
            index=True,
        ),
        sa.Column("sampled_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("chla_ug_l", sa.Float(), nullable=False),
        sa.Column("latitude", sa.Float(), nullable=True),
        sa.Column("longitude", sa.Float(), nullable=True),
        sa.Column("station", sa.String(length=120), nullable=True),
        sa.Column("source", sa.String(length=120), nullable=True),
    )


def downgrade() -> None:
    op.drop_table("lab_samples")
