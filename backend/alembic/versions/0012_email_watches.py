"""Email alerts for watched water bodies (double opt-in).

Strictly additive and reversible.
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision: str = "0012_email_watches"
down_revision: str | None = "0011_api_keys"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "email_watches",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column(
            "water_body_id",
            sa.Uuid(),
            sa.ForeignKey("water_bodies.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("email", sa.String(length=254), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("confirmed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("confirmation_sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_level", sa.String(length=10), nullable=True),
        sa.Column("api_base", sa.String(length=300), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("water_body_id", "email", name="uq_email_watch_wb_email"),
    )
    op.create_index("ix_email_watches_id", "email_watches", ["id"])
    op.create_index("ix_email_watches_water_body_id", "email_watches", ["water_body_id"])
    op.create_index("ix_email_watches_token_hash", "email_watches", ["token_hash"], unique=True)


def downgrade() -> None:
    op.drop_index("ix_email_watches_token_hash", table_name="email_watches")
    op.drop_index("ix_email_watches_water_body_id", table_name="email_watches")
    op.drop_index("ix_email_watches_id", table_name="email_watches")
    op.drop_table("email_watches")
