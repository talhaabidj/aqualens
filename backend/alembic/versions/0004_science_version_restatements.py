"""Record the science version of every assessment; add public restatements.

- ``risk_assessments.science_version`` — version of the public science that
  produced the score (existing rows: ``1.0.0``, the May 2026 science).
- ``restatements`` — one row per past assessment whose score or level changed
  when it was re-scored with newer science (old and new values, versions,
  reason, release link, scene id).

Strictly additive and reversible; existing rows stay valid.
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision: str = "0004_science_version_restatements"
down_revision: str | None = "0003_agent_layer"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("risk_assessments") as batch:
        batch.add_column(
            sa.Column(
                "science_version", sa.String(length=20), nullable=False, server_default="1.0.0"
            )
        )

    op.create_table(
        "restatements",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column(
            "session_id",
            sa.Uuid(),
            sa.ForeignKey("monitoring_sessions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("from_version", sa.String(length=20), nullable=False),
        sa.Column("to_version", sa.String(length=20), nullable=False),
        sa.Column("old_score", sa.Float(), nullable=False),
        sa.Column("new_score", sa.Float(), nullable=False),
        sa.Column("old_level", sa.String(length=20), nullable=False),
        sa.Column("new_level", sa.String(length=20), nullable=False),
        sa.Column("reason", sa.String(length=1000), nullable=False),
        sa.Column("release_url", sa.String(length=500), nullable=True),
        sa.Column("scene_id", sa.String(length=120), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_restatements_session_id", "restatements", ["session_id"])
    op.create_index("ix_restatements_id", "restatements", ["id"])


def downgrade() -> None:
    op.drop_index("ix_restatements_id", table_name="restatements")
    op.drop_index("ix_restatements_session_id", table_name="restatements")
    op.drop_table("restatements")
    with op.batch_alter_table("risk_assessments") as batch:
        batch.drop_column("science_version")
