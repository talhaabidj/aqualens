"""Explanation reuse: content key and source session on risk assessments.

Strictly additive and reversible.
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision: str = "0006_explanation_reuse"
down_revision: str | None = "0005_footprints"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("risk_assessments") as batch:
        batch.add_column(sa.Column("explanation_key", sa.String(length=64), nullable=True))
        batch.add_column(sa.Column("explanation_from", sa.Uuid(), nullable=True))
        batch.create_foreign_key(
            "fk_risk_assessments_explanation_from",
            "monitoring_sessions",
            ["explanation_from"],
            ["id"],
            ondelete="SET NULL",
        )
        batch.create_index("ix_risk_assessments_explanation_key", ["explanation_key"])


def downgrade() -> None:
    with op.batch_alter_table("risk_assessments") as batch:
        batch.drop_index("ix_risk_assessments_explanation_key")
        batch.drop_constraint("fk_risk_assessments_explanation_from", type_="foreignkey")
        batch.drop_column("explanation_from")
        batch.drop_column("explanation_key")
