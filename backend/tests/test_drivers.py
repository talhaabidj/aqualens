"""Physical drivers: NASA POWER parsing, Landsat surface temperature, notes, API."""

from __future__ import annotations

from datetime import UTC, date, datetime

import numpy as np
import pytest

from app.api.v1.endpoints import drivers as drivers_endpoint
from app.core.owner import owner_key_hash
from app.models.session import MonitoringSession, SessionStatus
from app.models.water_body import WaterBody
from app.services import drivers
from tests.conftest import TEST_OWNER_KEY

_OWNER = owner_key_hash(TEST_OWNER_KEY)

END = date(2026, 10, 4)


def _power(values: dict[str, float]) -> dict:
    return {"properties": {"parameter": {"PRECTOTCORR": values}}}


def test_parse_power_orders_days_and_drops_fill_values():
    rain = drivers.parse_power(
        _power({"20260928": 1.0, "20260929": 2.5, "20261003": -999.0, "20261004": 0.4}), END
    )
    days = [d for d, _ in rain.daily_mm]
    assert days[0] == date(2026, 9, 28) and days[-1] == END
    assert rain.total_mm == pytest.approx(3.9)
    assert rain.days_with_data == 3  # 29 Sep-2 Oct missing, 3 Oct is a fill value
    assert dict(rain.daily_mm)[date(2026, 10, 3)] is None


def _dn(celsius: float) -> int:
    return round((celsius + drivers.KELVIN - drivers.ST_OFFSET) / drivers.ST_SCALE)


def test_surface_temperature_uses_clear_water_away_from_shore():
    st = np.full((30, 30), _dn(26.0), dtype=np.uint16)
    st[:, :5] = _dn(40.0)  # hot shore band that erosion must exclude
    qa = np.full((30, 30), drivers.QA_WATER, dtype=np.uint16)
    qa[:, :5] = 0  # land
    qa[10:12, 10:12] |= 1 << 3  # a cloud over the water
    inside = np.ones((30, 30), dtype=bool)
    median, p10, p90, n = drivers.surface_temperature(st, qa, inside)
    assert median == pytest.approx(26.0, abs=0.05) and p10 <= median <= p90
    assert n < 30 * 25  # shore erosion and the cloud removed pixels


def test_surface_temperature_needs_enough_pixels():
    st = np.full((6, 6), _dn(20.0), dtype=np.uint16)
    qa = np.full((6, 6), drivers.QA_WATER, dtype=np.uint16)
    assert drivers.surface_temperature(st, qa, np.ones((6, 6), dtype=bool)) is None


def _temp(c: float) -> drivers.WaterTemperature:
    return drivers.WaterTemperature(c, c - 0.5, c + 0.5, 500, "LC08_X", "landsat-8", END, 0)


def test_interpret_flags_heavy_rain_and_warm_water():
    heavy = drivers.parse_power(_power({"20261001": 30.0, "20261002": 30.0}), END)
    notes = drivers.interpret(heavy, _temp(27.0))
    assert [(n.driver, n.level) for n in notes] == [("rainfall", "watch"), ("temperature", "watch")]
    dry = drivers.parse_power(_power({f"202609{d}": 0.0 for d in range(28, 31)}), END)
    calm = drivers.interpret(dry, _temp(12.0))
    assert all(n.level == "info" for n in calm)
    assert drivers.interpret(None, None) == []


def test_api_returns_drivers_and_caches_only_complete_answers(client, db_session, monkeypatch):
    wb = WaterBody(
        name="Rawal Lake",
        geometry={
            "type": "Polygon",
            "coordinates": [[[73.11, 33.69], [73.14, 33.69], [73.14, 33.71], [73.11, 33.69]]],
        },
        centroid={"type": "Point", "coordinates": [73.125, 33.70]},
        area_km2=4.6,
        source="test",
        owner_key_hash=_OWNER,
    )
    db_session.add(wb)
    db_session.commit()
    sess = MonitoringSession(
        water_body_id=wb.id,
        start_date=END,
        end_date=END,
        max_cloud_cover=30.0,
        status=SessionStatus.COMPLETE,
        scene_id="S2C_TEST",
        scene_capture_date=datetime(2026, 10, 4, 5, 40, tzinfo=UTC),
        owner_key_hash=_OWNER,
    )
    db_session.add(sess)
    db_session.commit()

    calls = []
    full_week = {
        f"2026{m:02d}{d:02d}": 1.0
        for m, d in [(9, 28), (9, 29), (9, 30), (10, 1), (10, 2), (10, 3), (10, 4)]
    }

    def fake_gather(geometry, lon, lat, reference):
        calls.append(reference)
        rain = drivers.parse_power(_power(full_week if len(calls) > 1 else {}), reference)
        result = drivers.Drivers(
            reference_date=reference, rainfall=rain, water_temperature=_temp(26.0)
        )
        if rain.days_with_data == 0:
            result.unavailable["rainfall"] = "lag"
        result.notes = drivers.interpret(rain, result.water_temperature)
        return result

    monkeypatch.setattr(drivers, "gather", fake_gather)
    drivers_endpoint._CACHE.clear()
    url = f"/api/v1/sessions/{sess.id}/drivers"
    first = client.get(url)
    assert first.status_code == 200 and first.headers["cache-control"] == "private, max-age=600"
    assert first.json()["unavailable"] == {"rainfall": "lag"}
    # Waiting for data (NASA POWER's lag): kept for six hours, then asked again.
    clock = [drivers_endpoint._now() + drivers_endpoint.PENDING_S + 1]
    monkeypatch.setattr(drivers_endpoint, "_now", lambda: clock[0])
    second = client.get(url).json()
    assert second["rainfall"]["total_mm"] == 7.0 and len(second["rainfall"]["daily"]) == 7
    assert second["water_temperature"]["celsius"] == 26.0
    client.get(url)
    assert calls == [END, END]  # third request served from the cache
    assert (
        client.get("/api/v1/sessions/00000000-0000-0000-0000-000000000000/drivers").status_code
        == 404
    )


def test_no_clear_landsat_view_is_final_once_its_window_has_passed():
    ref = date(2026, 10, 4)
    assert not drivers.thermal_window_closed(ref, date(2026, 10, 22))  # a scene may still arrive
    assert drivers.thermal_window_closed(ref, date(2026, 10, 23))


def test_an_answer_missing_only_final_drivers_is_kept(client, db_session, monkeypatch):
    wb = WaterBody(
        name="Lake",
        geometry={
            "type": "Polygon",
            "coordinates": [[[73.11, 33.69], [73.14, 33.69], [73.14, 33.71], [73.11, 33.69]]],
        },
        centroid={"type": "Point", "coordinates": [73.125, 33.70]},
        area_km2=4.6,
        source="test",
        owner_key_hash=_OWNER,
    )
    db_session.add(wb)
    db_session.commit()
    sess = MonitoringSession(
        water_body_id=wb.id,
        start_date=END,
        end_date=END,
        max_cloud_cover=30.0,
        status=SessionStatus.COMPLETE,
        scene_id="S2C_FINAL",
        scene_capture_date=datetime(2026, 10, 4, 5, 40, tzinfo=UTC),
        owner_key_hash=_OWNER,
    )
    db_session.add(sess)
    db_session.commit()
    week = {f"202610{d:02d}": 1.0 for d in range(1, 8)}
    calls = []

    def fake_gather(geometry, lon, lat, reference):
        calls.append(reference)
        result = drivers.Drivers(
            reference_date=reference, rainfall=drivers.parse_power(_power(week), date(2026, 10, 7))
        )
        result.unavailable["temperature"] = "no clear Landsat thermal view"
        result.settled.add("temperature")  # its window has passed
        return result

    monkeypatch.setattr(drivers, "gather", fake_gather)
    drivers_endpoint._CACHE.clear()
    url = f"/api/v1/sessions/{sess.id}/drivers"
    first = client.get(url)
    assert first.headers["cache-control"] == "private, max-age=3600"
    assert "settled" not in first.json() and "outages" not in first.json()
    client.get(url)
    assert len(calls) == 1  # the second visit is served from the cache


def test_an_answer_with_an_outage_is_never_kept(client, db_session, monkeypatch):
    wb = WaterBody(
        name="Lake",
        geometry={
            "type": "Polygon",
            "coordinates": [[[73.11, 33.69], [73.14, 33.69], [73.14, 33.71], [73.11, 33.69]]],
        },
        centroid={"type": "Point", "coordinates": [73.125, 33.70]},
        area_km2=4.6,
        source="test",
        owner_key_hash=_OWNER,
    )
    db_session.add(wb)
    db_session.commit()
    sess = MonitoringSession(
        water_body_id=wb.id, start_date=END, end_date=END, max_cloud_cover=30.0,
        status=SessionStatus.COMPLETE, scene_id="S2C_DOWN",
        scene_capture_date=datetime(2026, 10, 4, 5, 40, tzinfo=UTC),
        owner_key_hash=_OWNER,
    )  # fmt: skip
    db_session.add(sess)
    db_session.commit()
    calls = []

    def fake_gather(geometry, lon, lat, reference):
        calls.append(reference)
        result = drivers.Drivers(reference_date=reference)
        result.unavailable["rainfall"] = "rainfall service unreachable"
        result.outages.add("rainfall")
        return result

    monkeypatch.setattr(drivers, "gather", fake_gather)
    drivers_endpoint._CACHE.clear()
    url = f"/api/v1/sessions/{sess.id}/drivers"
    assert client.get(url).headers["cache-control"] == "no-store"
    client.get(url)
    assert len(calls) == 2


def test_land_use_shares_count_land_only_and_flag_nutrient_pressure():
    import numpy as np

    from app.services import drivers as d

    classes = np.full((20, 20), 10, np.uint8)  # tree cover
    classes[:, :8] = 40  # cropland
    classes[:2, 8:10] = 50  # built-up
    classes[15:, :] = 80  # permanent water: not land
    ring = np.ones_like(classes, dtype=bool)
    land = d.land_use_shares(classes, ring)
    assert land is not None and land.land_pixels == 300
    assert land.shares["cropland"] == round(8 * 15 / 300, 3)
    assert land.pressure_share == round((8 * 15 + 2 * 2) / 300, 3)
    note = d.interpret(None, None, land)[0]
    assert note.driver == "land_use" and note.level == "watch" and "fields or built-up" in note.text
    assert d.land_use_shares(classes, np.zeros_like(ring)) is None  # too few land pixels
