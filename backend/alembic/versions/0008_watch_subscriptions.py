"""Browser push subscriptions watching a water body.

Strictly additive and reversible.
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision: str = "0008_watch_subscriptions"
down_revision: str | None = "0007_llm_response_cache"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "watch_subscriptions",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column(
            "water_body_id",
            sa.Uuid(),
            sa.ForeignKey("water_bodies.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("endpoint", sa.String(length=1000), nullable=False),
        sa.Column("p256dh", sa.String(length=200), nullable=False),
        sa.Column("auth", sa.String(length=100), nullable=False),
        sa.Column("last_level", sa.String(length=10), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("water_body_id", "endpoint", name="uq_watch_wb_endpoint"),
    )
    op.create_index("ix_watch_subscriptions_water_body_id", "watch_subscriptions", ["water_body_id"])
    op.create_index("ix_watch_subscriptions_id", "watch_subscriptions", ["id"])


def downgrade() -> None:
    op.drop_index("ix_watch_subscriptions_id", table_name="watch_subscriptions")
    op.drop_index("ix_watch_subscriptions_water_body_id", table_name="watch_subscriptions")
    op.drop_table("watch_subscriptions")
