"""Lists say how many rows there are in all, and an overview reads each lake's newest look."""

from __future__ import annotations

from sqlmodel import Session

from app.core.database import get_engine
from app.models.session import SessionStatus
from tests.test_pipeline import _seed_session, _seed_water_body


def _bodies_with_sessions(polygon, per_body: int, bodies: int = 2):
    out = []
    with Session(get_engine()) as db:
        for _ in range(bodies):
            wb = _seed_water_body(db, polygon)
            ids = []
            for _ in range(per_body):
                sess = _seed_session(db, wb)
                sess.status = SessionStatus.COMPLETE
                db.add(sess)
                db.commit()
                ids.append(sess.id)
            out.append((wb.id, ids))
    return out


def test_lists_report_their_total_and_page_past_the_first(client, sample_polygon):
    (_, a), (_, b) = _bodies_with_sessions(sample_polygon, per_body=3)
    first = client.get("/api/v1/sessions?limit=4")
    second = client.get("/api/v1/sessions?limit=4&offset=4")
    assert first.headers["x-total-count"] == "6"
    assert len(first.json()) == 4 and len(second.json()) == 2
    seen = {s["id"] for s in first.json() + second.json()}
    assert seen == {str(i) for i in a + b}
    bodies = client.get("/api/v1/water-bodies?limit=1")
    assert bodies.headers["x-total-count"] == "2" and len(bodies.json()) == 1


def test_latest_gives_each_water_body_its_newest_completed_look(client, sample_polygon):
    (wb_a, a), (wb_b, b) = _bodies_with_sessions(sample_polygon, per_body=3)
    with Session(
        get_engine()
    ) as db:  # the newest of A is still running: A's latest is the one before
        running_id = _seed_session(db, _water_body(db, wb_a)).id
    response = client.get("/api/v1/sessions?latest=true&limit=500")
    assert response.headers["x-total-count"] == "2"
    latest = {s["water_body_id"]: s["id"] for s in response.json()}
    assert latest == {str(wb_a): str(a[-1]), str(wb_b): str(b[-1])}
    assert str(running_id) not in latest.values()
    one = client.get(f"/api/v1/sessions?latest=true&water_body_id={wb_b}").json()
    assert [s["id"] for s in one] == [str(b[-1])]


def _water_body(db, wb_id):
    from app.models.water_body import WaterBody

    return db.get(WaterBody, wb_id)


def test_the_browser_may_read_the_total(client):
    response = client.get("/api/v1/sessions", headers={"Origin": "http://localhost:3000"})
    assert "x-total-count" in response.headers.get("access-control-expose-headers", "").lower()
