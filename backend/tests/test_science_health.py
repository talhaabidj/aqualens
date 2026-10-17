"""Science health: the confidence mix of recent assessments, and when it counts as degraded."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta

from app.models.session import MonitoringSession, SessionStatus
from app.models.water_body import WaterBody
from app.services import science_health

NOW = datetime(2026, 10, 18, 12, tzinfo=UTC)


def add(db, water_body, level: str, days_ago: float, status=SessionStatus.COMPLETE) -> None:
    db.add(
        MonitoringSession(
            water_body_id=water_body.id,
            start_date=date(2026, 9, 1),
            end_date=date(2026, 10, 1),
            status=status,
            quality={"level": level},
            created_at=NOW - timedelta(days=days_ago),
        )
    )


def lake(db) -> WaterBody:
    body = WaterBody(
        name="Test lake",
        geometry={
            "type": "Polygon",
            "coordinates": [[[9.2, 45.9], [9.3, 45.9], [9.3, 46.0], [9.2, 46.0], [9.2, 45.9]]],
        },
    )
    db.add(body)
    db.commit()
    return body


def test_a_jump_in_insufficient_looks_is_degraded(db_session):
    body = lake(db_session)
    for i in range(10):
        add(db_session, body, "high" if i < 8 else "insufficient", 10)  # week before: 20 %
    for i in range(10):
        add(db_session, body, "insufficient" if i < 6 else "medium", 2)  # last week: 60 %
    add(db_session, body, "insufficient", 1, status=SessionStatus.FAILED)  # not completed: ignored
    db_session.commit()
    s = science_health.summary(db_session, now=NOW)
    assert s["recent"] == {
        "n": 10,
        "by_level": {"insufficient": 6, "medium": 4},
        "insufficient_share": 0.6,
    }
    assert s["previous"]["insufficient_share"] == 0.2
    assert s["status"] == "degraded"


def test_a_steady_share_or_few_looks_is_not_degraded(db_session):
    body = lake(db_session)
    for days in (10, 2):
        for i in range(10):
            add(db_session, body, "insufficient" if i < 6 else "low", days)  # 60 % both weeks
    db_session.commit()
    assert science_health.summary(db_session, now=NOW)["status"] == "ok"
    assert science_health.summary(db_session, now=NOW + timedelta(days=30))["status"] == "too_few"


def test_the_endpoint_reports_it_and_reuses_the_answer_for_a_minute(client, monkeypatch):
    from app.api.v1.endpoints import health

    health._CACHE.clear()
    calls = []
    real = science_health.summary
    monkeypatch.setattr(
        science_health, "summary", lambda db: calls.append(1) or real(db)  # type: ignore[func-returns-value]
    )
    body = client.get("/api/v1/health/science").json()
    assert body["status"] == "too_few" and body["window_days"] == 7
    client.get("/api/v1/health/science")
    assert len(calls) == 1
    health._CACHE.clear()
