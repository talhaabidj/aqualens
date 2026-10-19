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


def test_samples_to_the_worst_and_to_an_alert_station_against_a_random_order():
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
    # worst: day 1 found first (1 sample), day 2 second (2); a random order needs (3+1)/2 = 2 each
    assert result["samples_to_worst"] | {"saved_ci95": None} == {
        "aqualens": 1.5,
        "random": 2.0,
        "saved": 0.5,
        "saved_ci95": None,
    }
    # alert level: day 1 a (1 sample; random (3+1)/(2+1)), day 2 b (2; random 2)
    alert = result["samples_to_alert"]
    assert (alert["aqualens"], alert["random"], alert["saved"]) == (1.5, 1.67, 0.17)
    lo, hi = result["samples_to_worst"]["saved_ci95"]
    assert lo <= 0.5 <= hi
    assert result["usd_per_sample"] == sb.ELISA_USD
    assert "until the first alert-level result" in sb.markdown("NOAA", result)


def test_tied_scores_are_visited_in_a_random_order():
    import numpy as np

    score = np.array([70.0, 70.0, 10.0])
    worst = np.array([True, False, False])
    assert sb.expected_first(score, worst) == 1.5  # a group of 2 with 1 target: (2+1)/(1+1)
    assert sb.expected_first(np.zeros(3), worst) == 2.0  # random over the day: (3+1)/(1+1)
    assert sb.expected_first(np.array([5.0, 9.0, 1.0]), np.array([False, False, True])) == 3.0


def test_a_budget_of_k_samples_covers_the_worst_station_with_ties_in_a_random_order():
    import numpy as np

    worst = np.array([False, True, False, False])
    score = np.array([90.0, 50.0, 50.0, 10.0])
    assert sb.within(score, worst, 1) == 0.0  # the top station is not the worst
    assert sb.within(score, worst, 2) == 0.5  # one of the two tied stations fits
    assert sb.within(score, worst, 3) == 1.0
    assert sb.within(np.zeros(4), worst, 2) == 0.5  # random order: 1 - C(3,2)/C(4,2)


def test_the_budget_is_the_samples_each_order_needs_on_eight_days_in_ten():
    days = []
    for d in range(10):
        # AquaLens ranks the worst station first; 4 stations a day
        days += [m(f"2020-07-{d + 10:02d}", s, sc, c)
                 for s, sc, c in [("a", 90, 30.0), ("b", 50, 13.0), ("c", 40, 5.0), ("e", 20, 2.0)]]  # fmt: skip
    result = sb.backtest(days)
    assert result["budget"]["aqualens"] == 1
    assert result["budget"]["random"] == 4  # 1/4, 2/4, 3/4 < 0.8, 4/4
    assert result["worst_within"]["random"][:4] == [0.25, 0.5, 0.75, 1.0]
    assert "3 fewer" in sb.markdown("X", result)


def test_the_budget_interval_is_in_whole_samples():
    days = []
    for d in range(12):
        top = (
            ("a", 90, 30.0) if d % 3 else ("a", 90, 2.0)
        )  # the top pick is the worst on 2 days in 3
        days += [m(f"2020-08-{d + 10:02d}", s, sc, c)
                 for s, sc, c in [top, ("b", 50, 13.0), ("c", 40, 5.0), ("e", 20, 25.0 if d % 3 == 0 else 1.0)]]  # fmt: skip
    lo, hi = sb.backtest(days)["budget"]["saved_ci95"]
    assert lo == int(lo) and hi == int(hi) and lo <= hi
