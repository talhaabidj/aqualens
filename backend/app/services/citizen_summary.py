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

import re
from typing import Any, Literal

from pydantic import BaseModel, Field, ValidationError

from app.models.session import AOIType
from app.schemas.risk import RiskAssessmentRead
from app.services import bloom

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
    share_above_12: float | None = None,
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

    summary = _reporter_summary_or_none(
        reporter_payload=reporter_payload, risk=risk, evidence_count=evidence_count
    )
    if summary is None:
        summary = _band_summary(risk=risk, evidence_count=evidence_count)
    if aoi in (AOIType.LAND, AOIType.MIXED):
        summary.what_we_could_not_check = (
            f"{_part_land_note(water_fraction)} {summary.what_we_could_not_check}"
        )
    # Activity verdicts follow the deterministic band, whoever wrote the prose.
    summary.activities = activities_for(summary.tone)
    # A Low result with patches at the WHO alert level (the patch line's rule, app.services.bloom)
    # keeps its level, but its words must not say the water shows no algae.
    if bloom.patch_warning(share_above_12, risk.level) is not None:
        return _with_patches(summary)
    return summary


def _with_patches(summary: CitizenSummary) -> CitizenSummary:
    """A Low summary for water with patches at the WHO alert level: fixed text throughout, since a
    model's prose about the whole lake can say it shows no algae."""
    summary.headline = "Low overall, with algae patches"
    summary.bottom_line = (
        "Most of the water shows no warning signs, but patches of it reach the WHO alert level for "
        "algae. Swim and paddle away from green or scummy water, and keep dogs out of it. Germs "
        "cannot be seen from space, so never drink it untreated."
    )
    summary.safety_for_humans = (
        "Away from the patches, paddling, fishing and brief swimming look reasonable. Do not swim "
        "through green or scummy water, and don't drink untreated water: satellites can't detect "
        "bacteria, dissolved chemicals, or invisible contaminants."
    )
    summary.safety_for_pets_and_kids = (
        "Keep children and dogs away from green or scummy patches; dogs drink while swimming and lick "
        "their coat. Rinse off after contact."
    )
    summary.activities = [a.model_copy() for a in _PATCH_ACTIVITIES]
    return summary


def _band_summary(*, risk: RiskAssessmentRead, evidence_count: int) -> CitizenSummary:
    """The plain, fixed copy for the risk level."""
    level = str(risk.level)
    if level == "low":
        return _low_summary(risk=risk, evidence_count=evidence_count)
    if level == "high":
        return _high_summary(risk=risk, evidence_count=evidence_count)
    return _medium_summary(risk=risk, evidence_count=evidence_count)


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
        headline="No warning signs today",
        bottom_line=(
            "Fine for swimming, boating and fishing with the usual care. From space the water "
            "shows no sign of an algae bloom, mud or floating weed. Germs cannot be seen from "
            "space, so never drink it untreated."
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
        headline="Take care in the water today",
        bottom_line=(
            "Boating and fishing are fine with care; keep dogs out and don't swallow the water. "
            "From space it shows more algae, mud or floating weed than calm water does."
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
        "Keep people and pets out of the water. From space it shows the signs of an algae "
        "bloom or heavy pollution. "
    )
    if immediate:
        bottom += "Tell whoever manages this water today; a water sample confirms it."
    else:
        bottom += "A water sample confirms it."
    return CitizenSummary(
        tone="avoid",
        headline="Stay out of the water today",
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


# A Low result with algae patches: the water away from them is fine, the patches are not.
_PATCH_ACTIVITIES: list[Activity] = [
    Activity(
        key="swim",
        label="Swimming and paddling",
        verdict="care",
        text="Stay away from green or scummy patches, and rinse off afterwards.",
    ),
    Activity(
        key="pets",
        label="Dogs and pets",
        verdict="care",
        text="Keep dogs out of the patches: they drink while swimming, and algal toxins can kill a dog.",
    ),
    next(a for a in _ACTIVITIES["safe"] if a.key == "fish"),
    _DRINK,
]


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
    """What a satellite cannot see, in plain words, for the public card.

    The analyst's own limitations are technical ("remote sensing indices", "in-situ"); they stay
    with the score under "How the score was worked out" and are not repeated here (QA doc 28).
    """
    base = (
        "Bacteria, parasites, toxins and dissolved chemicals cannot be seen from space, so a "
        "calm reading is not a promise that the water is clean."
    )
    if evidence_count == 0:
        base += " Nobody has reported what they saw at the water for this look yet."
    return base


# A sentence that only disclaims (never an action or a warning): dropped from the card's lead.
_DISCLAIMER = re.compile(
    r"advisory only|does not constitute|not (a )?certif|certified (water|safety)"
    r"|(based|relies|relying) (entirely|solely|only) on (remote[- ]sensing|satellite)",
    re.IGNORECASE,
)
# The plain limits paragraph already says what no satellite can see. A Reporter sentence that only
# repeats it ("we could not check for toxins, bacteria or heavy metals") is dropped; one that says
# something about this look (cloud, the sources, an old photo) stays, even if it names a toxin.
_STANDARD_LIMIT = re.compile(
    r"bacteri|parasit|toxin|pathogen|heavy metal|chemical|contaminant|microb", re.IGNORECASE
)
_THIS_LOOK = re.compile(
    r"cloud|haze|smoke|shadow|glint|source|news|report|older|out of date|days? (old|ago)|part of"
    r"|edge|shore",
    re.IGNORECASE,
)
# Specialist words, translated in place so the sentence (and any advice in it) stays.
_PLAIN_TERMS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(p, re.IGNORECASE), plain)
    for p, plain in (
        (r"remote[- ]sensing (data|indices|imagery)", "satellite data"),
        (r"remote[- ]sensing", "the satellite"),
        (r"\bin[- ]situ\b", "on-site"),
        (r"spectral indices|\bindices\b", "satellite readings"),
        (r"\bNDCI\b", "the algae reading"),
        (r"\bNDTI\b", "the murkiness reading"),
        (r"\bNDVI\b", "the plant reading"),
        (r"\bM?NDWI\b", "the water test"),
        (r"\bturbidity\b", "murkiness"),
        (r"chlorophyll(?:-a)?(?: levels?| concentrations?)?", "algae"),
        (r"\b(?:(?:an?|the) )?(?:strong|clear|good) water signal", "a clear view of the water"),
        (r"\bindicators?\b", "signs"),
    )
]
# A Reporter sentence about what was seen (rather than advice): the lake-specific "why" on the card.
_OBSERVATION = re.compile(r"satellite|from space|photo|image|shows|showed|reading|seen", re.I)
# Advice that sends people to local information the satellite cannot have (Duo on MR 140): kept.
_LOCAL_ADVICE = re.compile(r"advisor|local|authorit|notice|health department|warning sign", re.I)

_DOUBLE_ARTICLE = re.compile(r"\b(the|an?) the\b", re.IGNORECASE)


def _plain(text: str, *, keep_if_only_disclaimers: bool = True) -> str:
    """``text`` in plain words: disclaimer sentences out, specialist terms translated.

    Only sentences that do nothing but disclaim are removed, so the lead (what to do today) and any
    real advice ("check for a local health advisory") stay; everything else keeps its sentence
    with the terms translated (Duo on MR 140). Unchanged if only disclaimers were there, unless
    ``keep_if_only_disclaimers`` is off (the limits box, which already has its plain paragraph).
    """
    sentences = re.split(r"(?<=[.!?])\s+", text.strip())
    kept = [s for s in sentences if s and not _DISCLAIMER.search(s)]
    if not kept and keep_if_only_disclaimers:
        kept = sentences
    translated = []
    for sentence in kept:
        for pattern, plain in _PLAIN_TERMS:
            sentence = pattern.sub(plain, sentence)
        # "The NDCI is high" would read "The the algae reading…"; keep one article.
        sentence = _DOUBLE_ARTICLE.sub(lambda m: "The" if m[1][0].isupper() else "the", sentence)
        # A sentence that opened with a term ("Turbidity is high") starts in capitals again.
        translated.append(sentence[:1].upper() + sentence[1:])
    return " ".join(translated)


def _lead(fixed: str, reporter: str) -> str:
    """The fixed copy with its "From space…" sentence replaced by the Reporter's observation, and
    the Reporter's pointer to local information (an advisory, the authority) after it."""
    sentences = [s for s in re.split(r"(?<=[.!?])\s+", reporter.strip()) if s]
    why = next((s for s in sentences if _OBSERVATION.search(s) and not _DISCLAIMER.search(s)), None)
    local = next(
        (
            s
            for s in sentences
            if s != why and _LOCAL_ADVICE.search(s) and not _DISCLAIMER.search(s)
        ),
        None,
    )
    parts = re.split(r"(?<=[.!?])\s+", fixed)
    if why is not None:
        parts = [why if p.startswith("From space") else p for p in parts]
    if local is not None:
        parts.append(local)
    return " ".join(parts)


def _this_look_only(text: str) -> str:
    """The Reporter's limits without sentences that repeat the standard ones (QA doc 28)."""
    sentences = re.split(r"(?<=[.!?])\s+", text.strip())
    return " ".join(
        s for s in sentences if s and (_THIS_LOOK.search(s) or not _STANDARD_LIMIT.search(s))
    )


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
    evidence_count: int = 0,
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

    # Plain words on the public card (QA doc 28: the Reporter kept adding "This assessment is based
    # entirely on remote sensing" despite its brief): disclaimer sentences go, specialist terms are
    # translated. What a satellite cannot see leads in plain words; the Reporter's own limits for
    # this look (weak sources, cloud) follow, so run-specific uncertainty is kept.
    # The first lines are what to do today, in the fixed plain copy for the level: the model was
    # told the same and still opened with "Satellite data shows background chlorophyll levels and a
    # strong water signal" (QA doc 28 re-check). Its own sentence about this lake is the "why".
    fixed = _band_summary(risk=risk, evidence_count=evidence_count)
    summary.headline = fixed.headline
    summary.bottom_line = _lead(fixed.bottom_line, _plain(summary.bottom_line))
    own = _plain(
        _this_look_only(summary.what_we_could_not_check or ""), keep_if_only_disclaimers=False
    )
    plain = _limitations_paragraph(risk=risk, evidence_count=evidence_count)
    summary.what_we_could_not_check = f"{plain} {own}".strip() if own else plain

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
