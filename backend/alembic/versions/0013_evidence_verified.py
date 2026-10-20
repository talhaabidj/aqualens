"""Field evidence: whether it may change the score.

An observation sent without the operator key or an organisation API key is kept and shown, but it
re-scores the assessment only once the operator confirms it. Rows that already exist shaped
published scores, so they are marked verified (no score changes on upgrade); new rows start
unverified. Strictly additive and reversible.
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision: str = "0013_evidence_verified"
down_revision: str | None = "0012_email_watches"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "field_evidence",
        sa.Column("verified", sa.Boolean(), nullable=False, server_default=sa.true()),
    )
    with op.batch_alter_table("field_evidence") as batch:
        batch.alter_column("verified", server_default=sa.false())


def downgrade() -> None:
    with op.batch_alter_table("field_evidence") as batch:
        batch.drop_column("verified")
