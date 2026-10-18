"""Where to sample first, checked against the lab: picks, ties and the random baseline."""

from __future__ import annotations

from app.science import sampling_backtest as sb
from app.science.noaa import MatchUp


def m(day: str, station: str, score: float, chla: float) -> MatchUp:
    return MatchUp(f"{day}_{station}", "item", "05.00", "x", chla, None, 0.0, score, "low")


def test_the_top_scored_station_is_compared_with_a_random_pick():
    day1 = [
        m("2020-07-01", "a", 80, 30.0),
        m("2020-07-01", "b", 40, 5.0),
        m("2020-07-01", "c", 20, 13.0),
    ]
    day2 = [
        m("2020-07-08", "a", 60, 2.0),
        m("2020-07-08", "b", 50, 14.0),
        m("2020-07-08", "c", 10, 3.0),
    ]
    result = sb.backtest(day1 + day2)
    assert result["days"] == 2
    # day 1: top pick a is at alert level and the worst; day 2: top pick a is neither
    assert result["top_pick_at_alert_level"]["rate"] == 0.5
    assert result["top_pick_is_worst"]["rate"] == 0.5
    assert result["random_pick_at_alert_level"] == round((2 / 3 + 1 / 3) / 2, 3)
    assert result["random_pick_is_worst"] == round(1 / 3, 3)


def test_tied_top_scores_share_the_pick_and_days_without_an_alert_or_too_few_stations_drop_out():
    tied = [m("2021-08-01", s, 70, c) for s, c in [("a", 40.0), ("b", 2.0)]] + [
        m("2021-08-01", "c", 10, 3.0)
    ]
    clean = [m("2021-08-02", s, 50, 1.0) for s in "abc"]  # no alert-level sample
    pair = [m("2021-08-03", s, 50, 30.0) for s in "ab"]  # only two stations
    result = sb.backtest(tied + clean + pair)
    assert result["days"] == 1
    assert result["top_pick_at_alert_level"]["rate"] == 0.5  # one of the two tied picks
    assert result["top_pick_is_worst"]["rate"] == 0.5
    assert sb.backtest(clean)["days"] == 0
    assert "no survey day" in sb.markdown("X", {"days": 0})


def test_the_bundled_lab_truth_reports_the_check(client):
    body = client.get("/api/v1/verified").json()
    first = body["lab_truth"]["sample_first"]
    assert first["days"] >= 20 and 0 <= first["top_pick_is_worst"]["rate"] <= 1
    assert first["top_pick_is_worst"]["ci95"][0] <= first["top_pick_is_worst"]["rate"]
    if body.get("lab_truth_out_of_sample"):
        assert body["lab_truth_out_of_sample"]["sample_first"]["days"] >= 20
