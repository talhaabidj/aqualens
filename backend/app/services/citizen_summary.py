"""Deterministic citizen-facing analysis summary.

Turns the technical risk-assessment + AOI classification into a short,
plain-English verdict aimed at a non-expert reading the session page or
PDF: *Is this water safe? What about my pets or kids? What couldn't we
check?* The output is computed without any LLM call — it's a templated
rewrite of values the risk model already produced, so it's free,
deterministic, and never mid-string-truncated.

The shape lives in :class:`CitizenSummary` and is rendered on:

* ``GET /api/v1/sessions/{id}`` → ``risk.citizen_summary`` (web UI)
* The PDF report's "What this means for you" panel.

The summary is intentionally cautious: AquaLens is advisory, never
certifying. The calmest verdict is "no warning signs", never "safe":
satellite indices can't detect bacteria or dissolved chemicals without
in-situ sampling. Each summary also carries a per-activity verdict
(swimming, pets, fishing, drinking) framed on WHO recreational-water
guidance; drinking untreated surface water is never endorsed.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field, ValidationError

from app.models.session import AOIType
from app.schemas.risk import RiskAssessmentRead

CitizenTone = Literal["safe", "caution", "avoid", "not_water", "unknown"]
ActivityKey = Literal["swim", "pets", "fish", "drink"]
ActivityVerdict = Literal["ok", "care", "avoid", "treat"]


class CitizenCitation(BaseModel):
    """One external source linked to the summary."""

    title: str | None = None
    uri: str
    published_at: str | None = None


class Activity(BaseModel):
    """What the reading means for one everyday use of the water."""

    key: ActivityKey
    label: str
    verdict: ActivityVerdict
    text: str


class CitizenSummary(BaseModel):
    """Plain-English verdict shown to the end user."""

    tone: CitizenTone
    headline: str
    bottom_line: str
    safety_for_humans: str
    safety_for_pets_and_kids: str
    what_we_could_not_check: str
    citations: list[CitizenCitation] = Field(default_factory=list)
    activities: list[Activity] = Field(default_factory=list)


# ---------------------------------------------------------------------
# Public entry point
# ---------------------------------------------------------------------


def build_citizen_summary(
    *,
    risk: RiskAssessmentRead | None,
    aoi_type: AOIType | str | None,
    water_fraction: float | None,
    evidence_count: int,
    reporter_payload: dict[str, Any] | None = None,
    quality: dict[str, Any] | None = None,
) -> CitizenSummary | None:
    """Build a citizen summary for one session, or ``None`` if there's
    nothing meaningful to say yet (session still processing, no risk
    row, no AOI classification)."""
    aoi = _coerce_aoi(aoi_type)
    insufficient = bool(quality) and quality.get("level") == "insufficient"

    # Whatever the outline's land share, only its water away from the shore is scored, so with
    # enough clear water the verdict below stands, about that water, and says so.
    if land_without_water(aoi, quality):
        return _not_water_summary(water_fraction=water_fraction)

    if risk is None:
        return None

    # Too little clear water to score (app.services.confidence): say so, never a verdict.
    if insufficient:
        summary = _insufficient_summary(quality)
        summary.activities = activities_for(summary.tone)
        return summary

    summary = _reporter_summary_or_none(reporter_payload=reporter_payload, risk=risk)
    if summary is None:
        level = str(risk.level)
        if level == "low":
            summary = _low_summary(risk=risk, evidence_count=evidence_count)
        elif level == "high":
            summary = _high_summary(risk=risk, evidence_count=evidence_count)
        else:
            summary = _medium_summary(risk=risk, evidence_count=evidence_count)
    if aoi in (AOIType.LAND, AOIType.MIXED):
        summary.what_we_could_not_check = (
            f"{_part_land_note(water_fraction)} {summary.what_we_could_not_check}"
        )
    # Activity verdicts follow the deterministic band, whoever wrote the prose.
    summary.activities = activities_for(summary.tone)
    return summary


def land_without_water(aoi_type: AOIType | str | None, quality: dict[str, Any] | None) -> bool:
    """A mostly-land outline with too little clear water to score, or with no confidence record
    (assessed before science 1.1.0): no verdict, no agents, nothing to sample. One rule for the
    summary, the pipeline's agent gate and the sampling planner."""
    if _coerce_aoi(aoi_type) != AOIType.LAND:
        return False
    return not quality or quality.get("level") == "insufficient"


# ---------------------------------------------------------------------
# Branches
# ---------------------------------------------------------------------


def _not_water_summary(*, water_fraction: float | None) -> CitizenSummary:
    pct = (
        f"Only about {water_fraction * 100:.0f}% of the area you picked is water."
        if water_fraction is not None and water_fraction > 0
        else "The area you picked doesn't appear to contain open water."
    )
    # Only water pixels away from the shore are ever scored (app.services.indices), so the land in
    # an outline never enters the numbers; here there is too little clear water for a verdict.
    return CitizenSummary(
        tone="not_water",
        headline="The area you picked is land, not water",
        bottom_line=(
            "We can't tell you about water quality here: there is little or no water for the "
            "satellite to measure. Pick a lake, river, or coastal patch and try again."
        ),
        safety_for_humans="Nothing to assess: there is too little water in this area for a reading.",
        safety_for_pets_and_kids="Same: no verdict for this area.",
        what_we_could_not_check=(
            f"{pct} The agents' analysis is skipped for an outline that is mostly land."
        ),
    )


def _part_land_note(water_fraction: float | None) -> str:
    share = (
        f"about {water_fraction * 100:.0f}% of the area you picked"
        if water_fraction is not None
        else "part of the area you picked"
    )
    return (
        f"This verdict is about the water only: {share} is water, and only that water, away "
        "from the shore, was measured. Draw a tighter outline if you meant different water."
    )


def _insufficient_summary(quality: dict[str, Any]) -> CitizenSummary:
    reasons = "; ".join(quality.get("reasons") or []) or "too few clear water pixels"
    cloud = quality.get("cloud_fraction")
    cloud_note = (
        f" About {cloud * 100:.0f}% of the area was under cloud."
        if isinstance(cloud, int | float) and cloud > 0.05
        else ""
    )
    return CitizenSummary(
        tone="unknown",
        headline="Not enough clear water to score",
        bottom_line=(
            "The satellite saw too little clear water here to judge its quality, so this "
            "assessment gives no risk level. Try again after the next clear overpass, or "
            "check locally."
        ),
        safety_for_humans="Unknown from space for this look; follow any local advisories.",
        safety_for_pets_and_kids="Unknown from space for this look; keep the usual caution.",
        what_we_could_not_check=f"Why: {reasons}.{cloud_note}",
    )


def _low_summary(*, risk: RiskAssessmentRead, evidence_count: int) -> CitizenSummary:
    return CitizenSummary(
        tone="safe",
        headline="No warning signs today, based on what the satellite can see",
        bottom_line=(
            "Indicators are in the calm range — no signs of an active algal "
            "bloom, heavy sediment plume, or other visible disturbance from "
            "above. That is not a guarantee: keep normal precautions."
        ),
        safety_for_humans=(
            "Typical recreational contact (paddling, fishing, brief swimming) "
            "looks reasonable. Don't drink untreated water — satellites can't "
            "detect bacteria, dissolved chemicals, or invisible contaminants."
        ),
        safety_for_pets_and_kids=(
            "Pets and children should be fine with normal supervision. Rinse "
            "off after contact and keep an eye out for floating scum or "
            "unusual smells, which can appear between satellite passes."
        ),
        what_we_could_not_check=_limitations_paragraph(risk=risk, evidence_count=evidence_count),
    )


def _medium_summary(*, risk: RiskAssessmentRead, evidence_count: int) -> CitizenSummary:
    return CitizenSummary(
        tone="caution",
        headline="Use caution — some indicators are elevated",
        bottom_line=(
            "One or more water-quality indicators are above the calm range. "
            "It's not a full alarm, but conditions warrant a closer look "
            "before significant contact."
        ),
        safety_for_humans=(
            "Avoid swallowing the water and limit prolonged immersion. If "
            "you notice green/brown discoloration, scum on the surface, or a "
            "musty smell up close, treat that as a stronger signal to stay "
            "out until a local sample confirms it's safe."
        ),
        safety_for_pets_and_kids=(
            "Don't let pets drink directly from this water and keep small "
            "children from putting their hands in their mouths after contact. "
            "Dogs are especially sensitive to cyanobacteria toxins."
        ),
        what_we_could_not_check=_limitations_paragraph(risk=risk, evidence_count=evidence_count),
    )


def _high_summary(*, risk: RiskAssessmentRead, evidence_count: int) -> CitizenSummary:
    immediate = str(risk.urgency) == "immediate"
    bottom = (
        "Indicators suggest an active water-quality problem — possible algal "
        "bloom, pollution plume, or major sediment event. "
    )
    if immediate:
        bottom += (
            "This warrants immediate action: notify the relevant local "
            "authority and avoid contact until a field sample confirms it's safe."
        )
    else:
        bottom += "Avoid contact until you can confirm conditions with a field sample."
    return CitizenSummary(
        tone="avoid",
        headline="Avoid contact — conditions look unsafe today",
        bottom_line=bottom,
        safety_for_humans=(
            "Don't swim, don't wade, and don't drink — even after boiling, "
            "since some cyanotoxins survive heat. If you've already been in "
            "the water and feel unwell, contact a clinician and mention the "
            "potential exposure."
        ),
        safety_for_pets_and_kids=(
            "Keep pets and children completely away from this water. Pets "
            "that lick wet fur after contact can ingest toxins; a single "
            "drink can be fatal for dogs during a severe cyanobacteria bloom."
        ),
        what_we_could_not_check=_limitations_paragraph(risk=risk, evidence_count=evidence_count),
    )


# ---------------------------------------------------------------------
# Everyday activities
# ---------------------------------------------------------------------

_DRINK = Activity(
    key="drink",
    label="Drinking",
    verdict="treat",
    text=(
        "Never drink untreated lake or river water. Satellites cannot see bacteria, "
        "parasites or dissolved chemicals."
    ),
)

_ACTIVITIES: dict[str, list[Activity]] = {
    "safe": [
        Activity(
            key="swim",
            label="Swimming and paddling",
            verdict="ok",
            text="Rinse off afterwards, and skip it if you see scum or green water.",
        ),
        Activity(
            key="pets",
            label="Dogs and pets",
            verdict="ok",
            text="Keep them out of any scum and rinse their coat afterwards.",
        ),
        Activity(
            key="fish",
            label="Fishing",
            verdict="ok",
            text="Follow local advice on eating fish from this water.",
        ),
        _DRINK,
    ],
    "caution": [
        Activity(
            key="swim",
            label="Swimming and paddling",
            verdict="care",
            text="Keep your head above water and do not swallow any. Stay out where the water looks green or scummy.",
        ),
        Activity(
            key="pets",
            label="Dogs and pets",
            verdict="avoid",
            text="Keep dogs out. They drink while swimming and lick their coat, and toxins can kill a dog.",
        ),
        Activity(
            key="fish",
            label="Fishing",
            verdict="care",
            text="Fine to fish. Clean the catch well, discard the guts and wash your hands.",
        ),
        _DRINK,
    ],
    "avoid": [
        Activity(
            key="swim",
            label="Swimming and paddling",
            verdict="avoid",
            text="Stay out of the water until a local sample shows it is clear.",
        ),
        Activity(
            key="pets",
            label="Dogs and pets",
            verdict="avoid",
            text="Keep pets well away from the water and the shoreline.",
        ),
        Activity(
            key="fish",
            label="Fishing",
            verdict="avoid",
            text="Do not eat fish from here until the water has been tested.",
        ),
        Activity(
            key="drink",
            label="Drinking",
            verdict="avoid",
            text=(
                "Do not use as a drinking source. Boiling does not destroy algal toxins; "
                "ask the water utility before use."
            ),
        ),
    ],
}


def activities_for(tone: CitizenTone) -> list[Activity]:
    """Per-activity verdicts for a tone; none when there is no water to judge."""
    return [a.model_copy() for a in _ACTIVITIES.get(tone, [])]


# ---------------------------------------------------------------------
# Shared bits
# ---------------------------------------------------------------------


def _limitations_paragraph(
    *,
    risk: RiskAssessmentRead,
    evidence_count: int,
) -> str:
    """Combine the model's structured limitations with the obvious gaps.

    The risk model already produces a ``limitations`` string, but it
    tends to be technical. We prepend a citizen-readable lead-in and
    fall back to a generic note when the field is empty.
    """
    base = (
        "Satellites can't see dissolved chemicals, bacteria, or anything "
        "underneath the water's surface — so a clean satellite reading "
        "isn't a certificate."
    )
    if evidence_count == 0:
        base += (
            " No one has submitted on-the-ground evidence for this session yet, "
            "which would normally tighten the verdict."
        )
    raw = (risk.limitations or "").strip()
    if raw:
        base += f" Model notes: {raw}"
    return base


def _coerce_aoi(value: AOIType | str | None) -> AOIType | None:
    if value is None:
        return None
    if isinstance(value, AOIType):
        return value
    try:
        return AOIType(str(value))
    except ValueError:
        return None


def _reporter_summary_or_none(
    *,
    reporter_payload: dict[str, Any] | None,
    risk: RiskAssessmentRead,
) -> CitizenSummary | None:
    """Validate and normalise a Reporter-produced summary payload.

    The Reporter output is optional and lives in a legacy JSON column.
    If it is malformed (or not present) we fall back to deterministic
    copy so the UI and PDF always have a stable summary.
    """
    if not isinstance(reporter_payload, dict) or not reporter_payload:
        return None

    try:
        summary = CitizenSummary.model_validate(reporter_payload)
    except ValidationError:
        return None

    # Guardrail: Reporter copy must respect the deterministic risk band. Prose written for another
    # band (a model that disagreed, or a level that a restatement changed afterwards) would contradict
    # the level beside it, so the deterministic copy for the current band is used instead.
    expected_tone: CitizenTone = {
        "low": "safe",
        "medium": "caution",
        "high": "avoid",
    }.get(str(risk.level), "unknown")
    if summary.tone != expected_tone:
        return None

    # Keep only URL-like citations so we never render junk links.
    filtered: list[CitizenCitation] = []
    for c in summary.citations:
        uri = (c.uri or "").strip()
        if uri.startswith("http://") or uri.startswith("https://"):
            filtered.append(c)
    summary.citations = filtered
    return summary


__all__ = [
    "Activity",
    "CitizenCitation",
    "CitizenSummary",
    "CitizenTone",
    "build_citizen_summary",
]
