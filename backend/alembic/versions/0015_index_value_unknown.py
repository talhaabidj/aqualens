"""Science 1.2.0: an index with no measurable pixel over the water is unknown (NULL).

An index whose bands all read at or below zero over the water (dark water under the BOA offset)
has no median: its value is stored as NULL and served as null, never NaN (which strict JSON
refuses) and never a value read from the land. Existing rows keep their values.
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision: str = "0015_index_value_unknown"
down_revision: str | None = "0014_restated_summaries"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("spectral_indices") as batch:
        batch.alter_column("value", existing_type=sa.Float(), nullable=True)


def downgrade() -> None:
    op.execute("DELETE FROM spectral_indices WHERE value IS NULL")
    with op.batch_alter_table("spectral_indices") as batch:
        batch.alter_column("value", existing_type=sa.Float(), nullable=False)
