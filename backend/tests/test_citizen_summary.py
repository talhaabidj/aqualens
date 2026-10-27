"""Smoke tests for the deterministic citizen-summary service.

These cover the public-facing branches: AOI-on-land, AOI-on-mixed,
and the three risk levels. They lock in the user-visible tone +
headline so accidental wording changes show up in code review.
"""

from __future__ import annotations

from datetime import datetime
from uuid import uuid4

import pytest

from app.models.session import AOIType
from app.schemas.risk import RiskAssessmentRead
from app.services.citizen_summary import _plain, build_citizen_summary


def _risk(
    level: str, urgency: str = "routine", limitations: str = "cloud cover 12%"
) -> RiskAssessmentRead:
    now = datetime.now()
    return RiskAssessmentRead(
        id=uuid4(),
        session_id=uuid4(),
        score=0.4,
        level=level,
        urgency=urgency,
        recommendation="recommendation",
        reasoning="reasoning",
        limitations=limitations,
        contributors={},
        model_id="gemini-2.5-flash",
        agent_trace_id=None,
        field_brief=None,
        created_at=now,
        updated_at=now,
    )


def test_land_aoi_returns_not_water_summary() -> None:
    summary = build_citizen_summary(
        risk=_risk("medium"),
        aoi_type=AOIType.LAND,
        water_fraction=0.05,
        evidence_count=0,
    )
    assert summary is not None
    assert summary.tone == "not_water"
    assert "land" in summary.headline.lower()
    assert "5%" in summary.what_we_could_not_check


def test_mixed_aoi_gets_a_verdict_about_its_water() -> None:
    summary = build_citizen_summary(
        risk=_risk("medium"),
        aoi_type=AOIType.MIXED,
        water_fraction=0.45,
        evidence_count=0,
    )
    assert summary is not None
    # Only water pixels away from the shore are scored, so the verdict stands, about that water.
    assert summary.tone == "caution"
    assert summary.activities
    assert summary.what_we_could_not_check.startswith("This verdict is about the water only")
    assert "about 45% of the area you picked is water" in summary.what_we_could_not_check
    text = " ".join([summary.bottom_line, summary.what_we_could_not_check]).lower()
    assert "vegetation" not in text and "soil" not in text and "mixes" not in text


def test_mixed_aoi_note_also_heads_the_reporters_summary() -> None:
    payload = {
        "tone": "safe",
        "headline": "Likely safe today",
        "bottom_line": "The water looks clear.",
        "safety_for_humans": "Fine for a swim.",
        "safety_for_pets_and_kids": "Fine.",
        "what_we_could_not_check": "Bacteria cannot be seen from space.",
    }
    summary = build_citizen_summary(
        risk=_risk("low"),
        aoi_type=AOIType.MIXED,
        water_fraction=0.3,
        evidence_count=0,
        reporter_payload=payload,
    )
    assert summary is not None
    assert summary.what_we_could_not_check.startswith("This verdict is about the water only")
    # The public card's limits are always the plain paragraph, after the part-land note.
    assert "cannot be seen from space" in summary.what_we_could_not_check


def test_mixed_aoi_with_too_little_clear_water_still_has_no_verdict() -> None:
    summary = build_citizen_summary(
        risk=_risk("medium"),
        aoi_type=AOIType.MIXED,
        water_fraction=0.25,
        evidence_count=0,
        quality={"level": "insufficient", "reasons": ["too few clear water pixels"]},
    )
    assert summary is not None
    assert summary.tone == "unknown"


def test_mostly_land_outline_with_enough_clear_water_gets_a_verdict_about_its_water() -> None:
    """A wide box around a whole lake is mostly land, but the lake in it was measured."""
    summary = build_citizen_summary(
        risk=_risk("high"),
        aoi_type=AOIType.LAND,
        water_fraction=0.07,
        evidence_count=0,
        quality={"level": "high"},
    )
    assert summary is not None
    assert summary.tone == "avoid"
    assert summary.activities
    assert "about 7% of the area you picked is water" in summary.what_we_could_not_check


def test_mostly_land_outline_with_too_little_clear_water_is_not_water() -> None:
    summary = build_citizen_summary(
        risk=_risk("medium"),
        aoi_type=AOIType.LAND,
        water_fraction=0.01,
        evidence_count=0,
        quality={"level": "insufficient", "reasons": ["too few clear water pixels"]},
    )
    assert summary is not None
    assert summary.tone == "not_water"
    assert not summary.activities


def test_low_risk_summary_is_safe_branch() -> None:
    summary = build_citizen_summary(
        risk=_risk("low"),
        aoi_type=AOIType.WATER,
        water_fraction=0.98,
        evidence_count=0,
    )
    assert summary is not None
    assert summary.tone == "safe"
    # The "what we couldn't check" paragraph always says what space cannot see.
    assert "cannot be seen from space" in summary.what_we_could_not_check.lower()
    # When nobody has reported from the water the paragraph says so.
    assert "nobody has reported" in summary.what_we_could_not_check.lower()


def test_high_risk_immediate_summary_escalates() -> None:
    summary = build_citizen_summary(
        risk=_risk("high", urgency="immediate", limitations="bloom suspected"),
        aoi_type=AOIType.WATER,
        water_fraction=0.99,
        evidence_count=2,
    )
    assert summary is not None
    assert summary.tone == "avoid"
    # Urgent: it says to tell whoever manages the water today, in plain words.
    assert "tell whoever manages this water today" in summary.bottom_line.lower()
    # Evidence count > 0 → drop the "no evidence yet" disclaimer.
    assert "nobody has reported" not in summary.what_we_could_not_check.lower()


def test_returns_none_when_no_risk_and_no_aoi() -> None:
    assert (
        build_citizen_summary(
            risk=None,
            aoi_type=None,
            water_fraction=None,
            evidence_count=0,
        )
        is None
    )


def test_reporter_payload_overrides_deterministic_copy_when_valid() -> None:
    summary = build_citizen_summary(
        risk=_risk("medium"),
        aoi_type=AOIType.WATER,
        water_fraction=0.99,
        evidence_count=1,
        reporter_payload={
            "tone": "caution",
            "headline": "Custom reporter headline",
            "bottom_line": "Reporter-provided copy.",
            "safety_for_humans": "Reporter humans guidance.",
            "safety_for_pets_and_kids": "Reporter pets guidance.",
            "what_we_could_not_check": "Reporter limitations.",
            "citations": [
                {
                    "title": "Local bulletin",
                    "uri": "https://example.com/water-bulletin",
                    "published_at": "2026-05-17",
                }
            ],
        },
    )
    assert summary is not None
    # The level's plain headline and first line stay; the Reporter's guidance and sources are used.
    assert summary.headline == "Take care in the water today"
    assert summary.safety_for_humans == "Reporter humans guidance."
    assert "Reporter limitations." in summary.what_we_could_not_check
    assert len(summary.citations) == 1


def test_reporter_payload_tone_is_guarded_by_deterministic_level() -> None:
    summary = build_citizen_summary(
        risk=_risk("high"),
        aoi_type=AOIType.WATER,
        water_fraction=0.98,
        evidence_count=0,
        reporter_payload={
            "tone": "safe",
            "headline": "Conflicting tone",
            "bottom_line": "Copy.",
            "safety_for_humans": "Guidance.",
            "safety_for_pets_and_kids": "Guidance.",
            "what_we_could_not_check": "Limits.",
            "citations": [],
        },
    )
    assert summary is not None
    assert summary.tone == "avoid"
    # Prose written for another band is dropped, not relabelled: the page must not say one thing
    # in the headline and another in the level beside it.
    assert summary.headline != "Conflicting tone"
    assert (
        summary.headline
        == build_citizen_summary(
            risk=_risk("high"), aoi_type=AOIType.WATER, water_fraction=0.98, evidence_count=0
        ).headline
    )


def _verdicts(summary) -> dict[str, str]:
    return {a.key: a.verdict for a in summary.activities}


def test_calm_water_has_no_warning_signs_but_is_never_called_safe() -> None:
    summary = build_citizen_summary(
        risk=_risk(level="low"), aoi_type=AOIType.WATER, water_fraction=0.95, evidence_count=0
    )
    assert summary is not None
    assert "safe" not in summary.headline.lower()
    assert _verdicts(summary) == {"swim": "ok", "pets": "ok", "fish": "ok", "drink": "treat"}


def test_activity_verdicts_follow_the_band() -> None:
    medium = build_citizen_summary(
        risk=_risk(level="medium"), aoi_type=AOIType.WATER, water_fraction=0.9, evidence_count=0
    )
    high = build_citizen_summary(
        risk=_risk(level="high"), aoi_type=AOIType.WATER, water_fraction=0.9, evidence_count=0
    )
    assert _verdicts(medium) == {"swim": "care", "pets": "avoid", "fish": "care", "drink": "treat"}
    assert set(_verdicts(high).values()) == {"avoid"}


def test_drinking_is_never_ok_and_land_has_no_activities() -> None:
    for level in ("low", "medium", "high"):
        s = build_citizen_summary(
            risk=_risk(level=level), aoi_type=AOIType.WATER, water_fraction=0.9, evidence_count=0
        )
        assert _verdicts(s)["drink"] in {"treat", "avoid"}
    land = build_citizen_summary(
        risk=_risk(level="low"), aoi_type=AOIType.LAND, water_fraction=0.0, evidence_count=0
    )
    assert land.activities == []


def test_reporter_prose_still_gets_deterministic_activities() -> None:
    summary = build_citizen_summary(
        risk=_risk(level="high"),
        aoi_type=AOIType.WATER,
        water_fraction=0.9,
        evidence_count=0,
        reporter_payload={
            "tone": "safe",
            "headline": "Reporter headline",
            "bottom_line": "b",
            "safety_for_humans": "h",
            "safety_for_pets_and_kids": "p",
            "what_we_could_not_check": "w",
        },
    )
    assert summary.tone == "avoid" and _verdicts(summary)["swim"] == "avoid"


def test_session_detail_schema_carries_activities() -> None:
    from app.schemas.session import CitizenSummaryRead

    summary = build_citizen_summary(
        risk=_risk(level="medium"), aoi_type=AOIType.WATER, water_fraction=0.9, evidence_count=0
    )
    read = CitizenSummaryRead(**summary.model_dump())
    assert [a.key for a in read.activities] == ["swim", "pets", "fish", "drink"]


def test_too_little_clear_water_gives_no_verdict_even_on_a_high_score() -> None:
    """Confidence 'insufficient': the summary says so and never shows a risk tone."""
    quality = {
        "level": "insufficient",
        "reasons": ["only 12 clear water pixels"],
        "cloud_fraction": 0.8,
    }
    summary = build_citizen_summary(
        risk=_risk("high", "elevated"),
        aoi_type=AOIType.WATER,
        water_fraction=0.9,
        evidence_count=0,
        quality=quality,
    )
    assert summary is not None
    assert summary.tone == "unknown"
    assert summary.headline == "Not enough clear water to score"
    assert "12 clear water pixels" in summary.what_we_could_not_check
    assert "80%" in summary.what_we_could_not_check


@pytest.mark.parametrize(
    ("aoi", "quality", "expected"),
    [
        (AOIType.LAND, None, True),  # before science 1.1.0: no confidence record
        (AOIType.LAND, {"level": "insufficient"}, True),
        (AOIType.LAND, {"level": "high"}, False),  # the lake in a wide box was measured
        (AOIType.MIXED, None, False),
        (AOIType.WATER, {"level": "insufficient"}, False),  # cloud: unscored, but water
        ("land", None, True),
    ],
)
def test_one_rule_says_when_an_outline_has_no_water_to_judge(aoi, quality, expected) -> None:
    from app.services.citizen_summary import land_without_water

    assert land_without_water(aoi, quality) is expected


def _reporter_card(bottom_line: str, could_not_check: str = "") -> object:
    payload = {
        "tone": "avoid",
        "headline": "Avoid water contact today",
        "bottom_line": bottom_line,
        "safety_for_humans": "Stay out.",
        "safety_for_pets_and_kids": "Keep pets out.",
        "what_we_could_not_check": could_not_check,
    }
    return build_citizen_summary(
        risk=_risk("high"),
        aoi_type=AOIType.WATER,
        water_fraction=0.95,
        evidence_count=0,
        reporter_payload=payload,
    )


def test_a_disclaimer_sentence_stays_off_the_card() -> None:
    """QA doc 28: the Reporter added a disclaimer to its first lines despite its brief."""
    summary = _reporter_card(
        "Do not enter the water today because the satellite shows a dense algae buildup. "
        "This assessment is based entirely on remote sensing without local testing."
    )
    assert summary.bottom_line == (
        "Keep people and pets out of the water. Do not enter the water today because the "
        "satellite shows a dense algae buildup. A water sample confirms it."
    )


def test_jargon_in_the_lead_is_translated_not_dropped() -> None:
    """Duo on MR 140: the action sentence must survive a specialist word in it."""
    summary = _reporter_card(
        "Do not enter the water today because remote sensing shows a dense algae bloom. "
        "Keep pets away."
    )
    assert summary.bottom_line == (
        "Keep people and pets out of the water. Do not enter the water today because the "
        "satellite shows a dense algae bloom. A water sample confirms it."
    )


def test_a_term_that_opens_a_sentence_is_translated_with_a_capital() -> None:
    """Duo on MR 140: no lowercase sentence starts, and no "the the" after an article."""
    summary = _plain("Remote sensing shows a dense bloom. Turbidity is high. The NDCI is elevated.")
    assert summary == (
        "The satellite shows a dense bloom. Murkiness is high. The algae reading is elevated."
    )


def test_real_advice_with_advisory_in_it_stays() -> None:
    summary = _reporter_card("Stay out today. Check for a local health advisory before swimming.")
    assert "local health advisory" in summary.bottom_line


def test_the_reporters_own_limits_follow_the_plain_paragraph() -> None:
    summary = _reporter_card(
        "Stay out today.",
        "No local news sources were found, and NDCI was read through thin cloud.",
    )
    text = summary.what_we_could_not_check
    assert text.startswith("Bacteria, parasites, toxins")
    assert "No local news sources were found" in text
    assert "NDCI" not in text and "the algae reading" in text


def test_the_reporters_limits_do_not_repeat_the_plain_paragraph() -> None:
    """QA doc 28 re-check: a fresh Manchar Lake run said twice that toxins and bacteria are unseen."""
    summary = _reporter_card(
        "Stay out today.",
        "This advisory relies entirely on satellite observations. We could not check for "
        "biological toxins, bacteria, or heavy metals due to a lack of recent on-site water "
        "sampling. Thin cloud covered part of the lake, so toxins there may be missed.",
    )
    text = summary.what_we_could_not_check
    assert text.count("acteria") == 1  # once, in the plain paragraph
    assert "relies entirely" not in text
    # A sentence about this look stays, even though it names toxins.
    assert text.endswith("Thin cloud covered part of the lake, so toxins there may be missed.")


def test_a_limits_box_of_only_disclaimers_keeps_just_the_plain_paragraph() -> None:
    """QA doc 28 re-check: "This advisory relies entirely on satellite observations." stayed."""
    summary = _reporter_card(
        "Stay out today.", "This advisory relies entirely on satellite observations."
    )
    assert summary.what_we_could_not_check.startswith("Bacteria, parasites, toxins")
    assert "relies entirely" not in summary.what_we_could_not_check


def test_the_card_leads_with_what_to_do_and_the_reporter_says_what_was_seen() -> None:
    """QA doc 28 re-check (Rawal Lake, flash-lite): the model opened with jargon despite its brief."""
    summary = build_citizen_summary(
        risk=_risk("medium"),
        aoi_type=AOIType.WATER,
        water_fraction=0.99,
        evidence_count=0,
        reporter_payload={
            "tone": "caution",
            "headline": "Exercise caution near Rawal Lake today due to elevated chlorophyll indicators.",
            "bottom_line": "Satellite data shows background chlorophyll levels and a strong water "
            "signal. Proceed with caution and avoid direct ingestion.",
            "safety_for_humans": "Avoid swallowing the water.",
            "safety_for_pets_and_kids": "Keep pets out.",
            "what_we_could_not_check": "",
        },
    )
    assert summary is not None
    assert summary.headline == "Take care in the water today"
    assert summary.bottom_line == (
        "Boating and fishing are fine with care; keep dogs out and don't swallow the water. "
        "Satellite data shows background algae and a clear view of the water."
    )


def test_the_water_signal_after_the_reads_once() -> None:
    """Duo on MR 145: "The strong water signal" must not become "The a clear view…"."""
    assert _plain("The strong water signal suggests open water.") == (
        "A clear view of the water suggests open water."
    )


def test_a_disclaimer_naming_an_advisory_is_not_kept_as_local_advice() -> None:
    """Duo on MR 145: "advisory" in a disclaimer is not a pointer to local information."""
    summary = _reporter_card("This advisory relies entirely on satellite observations.")
    assert "relies entirely" not in summary.bottom_line


def test_a_low_card_keeps_never_drink_it_untreated() -> None:
    """Duo on MR 145: the observation replaces only what was seen, not the drinking caveat."""
    summary = build_citizen_summary(
        risk=_risk("low"),
        aoi_type=AOIType.WATER,
        water_fraction=0.99,
        evidence_count=0,
        reporter_payload={
            "tone": "safe",
            "headline": "Clear today",
            "bottom_line": "Satellite data shows clear water with little algae.",
            "safety_for_humans": "Usual care.",
            "safety_for_pets_and_kids": "Usual care.",
            "what_we_could_not_check": "",
        },
    )
    assert summary is not None
    assert summary.bottom_line == (
        "Fine for swimming, boating and fishing with the usual care. Satellite data shows clear "
        "water with little algae. Germs cannot be seen from space, so never drink it untreated."
    )


def _low_with(share: float | None, *, level: str = "low", **kw: object) -> object:
    return build_citizen_summary(
        risk=_risk(level),
        aoi_type=AOIType.WATER,
        water_fraction=0.99,
        evidence_count=0,
        reporter_payload={
            "tone": "safe",
            "headline": "Reporter headline",
            "bottom_line": "The image reveals clear open water without unusual algae.",
            "safety_for_humans": "Reporter humans guidance.",
            "safety_for_pets_and_kids": "Reporter pets guidance.",
            "what_we_could_not_check": "Reporter limitations.",
        },
        share_above_12=share,
        **kw,
    )


def test_a_low_result_with_patches_says_so_and_drops_the_prose_that_says_no_algae() -> None:
    """27 Oct, Lake Taihu: Low, 29 % of the water at WHO alert level 1, and the card read "No warning
    signs today ... without unusual algae" above the patch line."""
    summary = _low_with(0.29)
    assert summary.tone == "safe"
    assert summary.headline == "Low overall, with algae patches"
    assert "part of its water reaches the WHO alert level" in summary.bottom_line
    assert "without unusual algae" not in summary.bottom_line
    assert "Reporter" not in summary.safety_for_humans + summary.safety_for_pets_and_kids
    assert "Reporter limitations." in summary.what_we_could_not_check
    verdicts = {a.key: a.verdict for a in summary.activities}
    assert verdicts == {"swim": "care", "pets": "care", "fish": "ok", "drink": "treat"}


@pytest.mark.parametrize(
    ("share", "level"),
    [(0.09, "low"), (None, "low"), (0.6, "medium"), (0.9, "high")],
)
def test_no_patch_wording_below_the_patch_line_or_on_a_higher_level(
    share: float | None, level: str
) -> None:
    summary = _low_with(share, level=level)
    assert summary.headline != "Low overall, with algae patches"
    assert all(a.verdict != "care" or level != "low" for a in summary.activities)


def test_an_unscored_look_gets_no_patch_wording() -> None:
    summary = _low_with(0.5, quality={"level": "insufficient", "scored_pixels": 3, "reasons": []})
    assert summary.headline == "Not enough clear water to score"


def test_the_patch_wording_holds_beside_the_most_line_too() -> None:
    """From 50 % the patch line says "Most of this water reaches"; the summary must not say the
    opposite (a Low level makes that share a rounding edge, but the words must agree anyway)."""
    summary = _low_with(0.6)
    text = " ".join([summary.headline, summary.bottom_line, summary.safety_for_humans])
    assert "Most of the water shows no warning signs" not in text
    assert "Away from the patches" not in text
    assert "part of its water reaches the WHO alert level" in summary.bottom_line
