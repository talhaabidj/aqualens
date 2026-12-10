"""Add an owner-key hash to water bodies and monitoring sessions.

Existing rows stay NULL. They are not readable until a new session is
created with a key. The column is additive and reversible.
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision: str = "0004_owner_key"
down_revision: str | None = "0019_session_bloom"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("water_bodies") as batch:
        batch.add_column(sa.Column("owner_key_hash", sa.String(length=64), nullable=True))
        batch.create_index("ix_water_bodies_owner_key_hash", ["owner_key_hash"])
    with op.batch_alter_table("monitoring_sessions") as batch:
        batch.add_column(sa.Column("owner_key_hash", sa.String(length=64), nullable=True))
        batch.create_index("ix_monitoring_sessions_owner_key_hash", ["owner_key_hash"])


def downgrade() -> None:
    with op.batch_alter_table("monitoring_sessions") as batch:
        batch.drop_index("ix_monitoring_sessions_owner_key_hash")
        batch.drop_column("owner_key_hash")
    with op.batch_alter_table("water_bodies") as batch:
        batch.drop_index("ix_water_bodies_owner_key_hash")
        batch.drop_column("owner_key_hash")
