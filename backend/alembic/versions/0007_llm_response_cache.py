"""Model response cache for identical requests.

Strictly additive and reversible.
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision: str = "0007_llm_response_cache"
down_revision: str | None = "0006_explanation_reuse"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "llm_response_cache",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column("key", sa.String(length=64), nullable=False),
        sa.Column("agent", sa.String(length=40), nullable=False),
        sa.Column("model", sa.String(length=80), nullable=False),
        sa.Column("response", sa.JSON(), nullable=False),
        sa.Column("tokens_in", sa.Integer(), nullable=False),
        sa.Column("tokens_out", sa.Integer(), nullable=False),
        sa.Column("hits", sa.Integer(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_llm_response_cache_key", "llm_response_cache", ["key"], unique=True)
    op.create_index("ix_llm_response_cache_id", "llm_response_cache", ["id"])


def downgrade() -> None:
    op.drop_index("ix_llm_response_cache_id", table_name="llm_response_cache")
    op.drop_index("ix_llm_response_cache_key", table_name="llm_response_cache")
    op.drop_table("llm_response_cache")
