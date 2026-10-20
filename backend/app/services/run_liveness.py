"""Liveness of running assessments.

Assessments run inside the API process (FastAPI ``BackgroundTasks``). When that process stops while a
run is in progress (a deploy, a scale-in, an out-of-memory kill), nothing is left to finish the run,
and its row would say "processing" for ever: the page keeps polling and the run cannot be removed.

So a running assessment touches ``updated_at`` every ``HEARTBEAT_S`` seconds (``heartbeat``), and a
sweeper in every API process marks pending or processing runs that have had no heartbeat for
``STALE_AFTER_S`` as failed, with a message that says to run them again (``sweep``). The sweep is one
conditional UPDATE, so several instances can run it at once, and it runs at start-up, so a service
that scaled to zero cleans up as soon as it wakes.
"""

from __future__ import annotations

import threading
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timedelta
from uuid import UUID

from sqlalchemy import update
from sqlmodel import Session

from app.core.database import get_engine
from app.core.logging import get_logger
from app.models.base import utcnow
from app.models.session import MonitoringSession, SessionStatus

LOGGER = get_logger(__name__)

HEARTBEAT_S = 30
STALE_AFTER_S = 300  # ten missed heartbeats
SWEEP_S = 60
RUNNING = (SessionStatus.PENDING, SessionStatus.PROCESSING)
INTERRUPTED_MESSAGE = (
    "This assessment was interrupted: the service restarted while it was running. "
    "Nothing was scored. Run it again."
)


def touch(session_id: UUID) -> None:
    """Record that the run of ``session_id`` is alive (only while it is still running)."""
    try:
        with Session(get_engine()) as db:
            db.exec(
                update(MonitoringSession)
                .where(MonitoringSession.id == session_id, MonitoringSession.status.in_(RUNNING))
                .values(updated_at=utcnow())
            )
            db.commit()
    except Exception:  # a missed beat is retried on the next one; the run itself goes on
        LOGGER.warning("Heartbeat failed for session %s", session_id, exc_info=True)


@contextmanager
def heartbeat(session_id: UUID, every: float = HEARTBEAT_S) -> Iterator[None]:
    """Touch the run every ``every`` seconds until the block ends."""
    stop = threading.Event()

    def beat() -> None:
        while not stop.wait(every):
            touch(session_id)

    thread = threading.Thread(target=beat, name=f"heartbeat-{session_id}", daemon=True)
    thread.start()
    try:
        yield
    finally:
        stop.set()
        thread.join(timeout=5)


def sweep(now: datetime | None = None) -> int:
    """Mark runs with no heartbeat for ``STALE_AFTER_S`` as failed; return how many. O(stale rows)."""
    now = now or utcnow()
    with Session(get_engine()) as db:
        result = db.exec(
            update(MonitoringSession)
            .where(
                MonitoringSession.status.in_(RUNNING),
                MonitoringSession.updated_at < now - timedelta(seconds=STALE_AFTER_S),
            )
            .values(
                status=SessionStatus.FAILED,
                status_message=INTERRUPTED_MESSAGE,
                updated_at=now,
            )
        )
        db.commit()
    count = int(result.rowcount or 0)
    if count:
        LOGGER.warning("Marked %d interrupted assessment(s) as failed", count)
    return count


def start_sweeper(stop: threading.Event, every: float = SWEEP_S) -> threading.Thread:
    """Sweep now and then every ``every`` seconds until ``stop`` is set."""

    def loop() -> None:
        while True:
            try:
                sweep()
            except Exception:  # the database may be starting too; try again next round
                LOGGER.warning("Sweeping interrupted assessments failed", exc_info=True)
            if stop.wait(every):
                return

    thread = threading.Thread(target=loop, name="interrupted-run-sweeper", daemon=True)
    thread.start()
    return thread
