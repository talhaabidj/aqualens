"""A line of the watcher's own on each watch: alert when the score or the chlorophyll estimate
crosses it, in either direction, next to the level-change alert every watch already gets.

``threshold_metric`` is "score" (0-100) or "chla" (estimated chlorophyll-a, µg/L);
``threshold_value`` the line; ``threshold_above`` the last state announced (NULL until the first
assessment after the watch was set), so a crossing is announced once. ``pending_threshold`` on an
email watch is a confirmed watcher's new wish (a line, or none), applied only when the link made
for it (``pending_token_hash``) is followed, so no one changes another person's alerts by knowing
their address; the watcher's own token, and so the stop links in every email already sent, stay.
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision: str = "0017_watch_thresholds"
down_revision: str | None = "0016_session_requested_by"
branch_labels = None
depends_on = None

TABLES = ("email_watches", "watch_subscriptions")


def upgrade() -> None:
    for table in TABLES:
        with op.batch_alter_table(table) as batch:
            batch.add_column(sa.Column("threshold_metric", sa.String(length=20), nullable=True))
            batch.add_column(sa.Column("threshold_value", sa.Float(), nullable=True))
            batch.add_column(sa.Column("threshold_above", sa.Boolean(), nullable=True))
    with op.batch_alter_table("email_watches") as batch:
        batch.add_column(sa.Column("pending_threshold", sa.JSON(), nullable=True))
        batch.add_column(sa.Column("pending_token_hash", sa.String(length=64), nullable=True))
        batch.create_index(
            "ix_email_watches_pending_token_hash", ["pending_token_hash"], unique=False
        )


def downgrade() -> None:
    with op.batch_alter_table("email_watches") as batch:
        batch.drop_index("ix_email_watches_pending_token_hash")
        batch.drop_column("pending_token_hash")
        batch.drop_column("pending_threshold")
    for table in TABLES:
        with op.batch_alter_table(table) as batch:
            batch.drop_column("threshold_above")
            batch.drop_column("threshold_value")
            batch.drop_column("threshold_metric")
