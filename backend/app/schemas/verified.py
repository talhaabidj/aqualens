"""Schemas for the public verification page."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel

from app.schemas.footprint import FootprintDigest, IntervalRead
from app.schemas.restatement import RestatementRead


class InvariantCheck(BaseModel):
    name: str
    passed: bool
    value: float | None
    threshold: float | None
    detail: str
    known: bool
    reason: str | None = None


class ReferenceSite(BaseModel):
    id: str
    name: str
    kind: str
    lon: float
    lat: float
    item_id: str
    processing_baseline: str | None
    score: float | None
    level: str
    water_fraction: float | None
    invariants: list[InvariantCheck]
    regressions: list[str]


class EarthTruthSummary(BaseModel):
    sites: int
    invariant_failures: int
    new_violations: list[str]
    known_violations: list[str]
    resolved_known_violations: list[str]
    sites_with_regressions: int
    status: Literal["pass", "known", "moved", "fail"]
    exit_code: int
    passed: bool


class EarthTruthRun(BaseModel):
    status: Literal["pass", "known", "moved", "fail"]
    checked_at: str
    runtime_ms: float
    summary: EarthTruthSummary
    sites: list[ReferenceSite]
    cross_baseline: list[InvariantCheck]


class BuildInfo(BaseModel):
    version: str
    revision: str | None
    science_version: str


class DataSource(BaseModel):
    name: str
    role: str
    licence: str
    url: str


class RestatementDigest(BaseModel):
    total: int
    latest: list[RestatementRead]


class ChlaEstimate(BaseModel):
    median_abs_error_ug_l: float
    median_bias_ug_l: float
    who_band_agreement: float


class RiskLevelTruth(BaseModel):
    """The public risk level against the lab's WHO band: the alerts it catches and its false alarms."""

    who_band_agreement: float
    alert_level_1_or_above: int
    of_those_flagged_medium_or_high: int
    below_alert_level_1: int
    of_those_flagged_medium_or_high_anyway: int
    alert_precision: float | None = None
    alert_recall: float | None = None


class LabTruthBlock(BaseModel):
    n: int
    spearman_rho: float | None = None
    ci95: list[float] | None = None
    chla_estimate: ChlaEstimate | None = None
    risk_level: RiskLevelTruth | None = None
    microcystin_at_or_above_epa: int
    of_those_flagged_medium_or_high: int
    median_lab_chla_ug_l: float | None = None


class PlannerCalibration(BaseModel):
    """The sampling planner's uncertainty, measured (app.science.planner_calibration)."""

    sigma_at_look_points: float
    drift_points_per_day: float
    look_n: int
    lab_pairs: int
    component: str
    limits: str


class SampleRate(BaseModel):
    rate: float
    ci95: list[float]


class SampleCount(BaseModel):
    """Mean samples per survey day to reach a target station, AquaLens's order against a random one."""

    aqualens: float
    random: float
    saved: float
    saved_ci95: list[float]


class WorstWithin(BaseModel):
    """Share of survey days the worst station is among the first k samples, k = 1, 2, …"""

    k: list[int]
    aqualens: list[float]
    random: list[float]


class SampleBudget(BaseModel):
    """Samples a day each order needs to catch the worst station on ``coverage`` of days."""

    coverage: float
    aqualens: int | None = None
    random: int | None = None
    saved_ci95: list[float] | None = None


class SampleFirst(BaseModel):
    """Lab survey days: was the station AquaLens scores highest where the lab found the worst water?
    (app.science.sampling_backtest)"""

    days: int
    stations_per_day: float | None = None
    top_pick_at_alert_level: SampleRate | None = None
    random_pick_at_alert_level: float | None = None
    top_pick_is_worst: SampleRate | None = None
    random_pick_is_worst: float | None = None
    samples_to_worst: SampleCount | None = None
    samples_to_alert: SampleCount | None = None
    worst_within: WorstWithin | None = None
    budget: SampleBudget | None = None
    usd_per_sample: float | None = None
    alert_ug_l: float | None = None


class LabTruth(BaseModel):
    """AquaLens vs NOAA water samples analysed in a lab (app.science.noaa)."""

    overall: LabTruthBlock
    by_era: dict[str, LabTruthBlock]
    by_year: dict[str, LabTruthBlock] = {}
    sample_first: SampleFirst | None = None
    epa_microcystin_ug_l: float
    first_sample: str
    last_sample: str
    planner_calibration: PlannerCalibration | None = None


class OutOfSampleLabTruth(BaseModel):
    """AquaLens vs lab chlorophyll-a from lakes and rivers no AquaLens choice was made on
    (app.science.gloria)."""

    overall: LabTruthBlock
    by_era: dict[str, LabTruthBlock]
    by_year: dict[str, LabTruthBlock] = {}
    sample_first: SampleFirst | None = None
    by_region: dict[str, LabTruthBlock]
    samples_considered: int
    countries: list[str]
    places: int
    first_sample: str
    last_sample: str
    source: str
    url: str
    licence: str


class LedgerRule(BaseModel):
    id: str
    text: str
    checked: int
    status: Literal["pass", "fail", "pending"]
    failures: list[str]


class LedgerCounts(BaseModel):
    merge_requests: int
    person_entries: int
    agent_entries: int
    agents_started: int
    agent_commits: int


class LoopStep(BaseModel):
    """One step of a science loop: a person's action or an agent's run, with its lifecycle stage."""

    stage: str
    kind: str
    at: str
    actor: str
    actor_type: Literal["person", "agent"]
    agent: str | None = None
    summary: str
    url: str


class AgentTokens(BaseModel):
    input: int
    cache_write: int
    cache_read: int
    output: int


class AgentFootprint(BaseModel):
    """SCI for AI of one fix's agent sessions (app.green.agents): calls and tokens counted from
    each session's checkpoints, carbon, energy and water as a Monte Carlo median and 90 % interval.
    """

    sessions: int
    of_runs: int
    calls: int
    tokens: AgentTokens
    runner_seconds: float
    energy_wh: IntervalRead
    co2e_g: IntervalRead
    water_ml: IntervalRead
    model_share: float


class ScienceLoop(BaseModel):
    """One science fix from its evidence issue to the release, read from the approval ledger
    (app.services.ledgers.loops)."""

    mr: str
    kind: Literal["science", "security"] = "science"
    mr_url: str
    issue: str | None = None
    issue_url: str | None = None
    title: str
    opened_at: str
    merged_at: str
    released_at: str | None = None
    hours_to_merge: float | None = None
    hours_to_release: float | None = None
    go_aheads: int
    agent_runs: int
    agent_footprint: AgentFootprint | None = None
    agent_commits: int
    person_actions: int
    steps: list[LoopStep]


class LedgerSummary(BaseModel):
    """One release's approval ledger in brief (ci/approval_ledger.py)."""

    version: str
    tag: str
    built_at: str
    head: str
    ok: bool
    counts: LedgerCounts
    rules: list[LedgerRule]
    commit: str
    previous_tag: str | None
    chain_intact: bool
    loops: list[ScienceLoop] = []


class LedgerCommit(BaseModel):
    id: str
    at: str
    agent: str | None


class LedgerEntry(BaseModel):
    """One decision or agent step, with the GitLab API path it was read from and its hashes."""

    kind: Literal[
        "issue-opened",
        "mr-opened",
        "commits",
        "person-note",
        "agent-note",
        "agent-started",
        "ready",
        "review-request",
        "approval",
        "status",
        "assignment",
        "label",
        "job",
        "merged",
        "published",
    ]
    subject: str
    at: str
    actor: str
    actor_type: Literal["person", "agent"]
    summary: str
    url: str
    api: str
    sha256: str
    chain: str
    agent: str | None = None
    job: str | None = None
    status: str | None = None
    commit: str | None = None
    head: str | None = None
    finished_at: str | None = None
    body_sha256: str | None = None
    commits: list[LedgerCommit] | None = None


class LedgerRead(LedgerSummary):
    science_owners: list[str]
    links: dict[str, list[str]]
    entries: list[LedgerEntry]


class VerifiedRead(BaseModel):
    build: BuildInfo
    earth_truth: EarthTruthRun
    restatements: RestatementDigest
    footprint: FootprintDigest | None = None
    lab_truth: LabTruth | None = None
    lab_truth_out_of_sample: OutOfSampleLabTruth | None = None
    approvals: list[LedgerSummary] = []
    sources: list[DataSource]


class LiveCheck(BaseModel):
    check: str
    value: float
    limit: float
    known: str | None = None
    """The reason a person recorded it as a known condition of the lake (watch_decisions.json)."""


class LiveLake(BaseModel):
    site: str
    acquired: str | None = None
    baseline: str | None = None
    level: str | None = None
    skipped: str | None = None
    error: str | None = None
    failing: list[LiveCheck] = []


class LiveIssue(BaseModel):
    iid: int
    title: str
    url: str


class ProviderFailing(BaseModel):
    site: str
    scene: str | None = None
    observed: str


class ProviderClause(BaseModel):
    """One clause of the data provider contract (app.science.provider_contract)."""

    name: str
    severity: str
    """``break`` (the provider no longer delivers what AquaLens assumes) or ``info``."""
    expected: str
    detail: str
    passing: int
    """How many watched lakes passed it."""
    unread: int = 0
    """How many watched lakes it could not be read on (neither a pass nor a break)."""
    failing: list[ProviderFailing] = []
    known: str | None = None
    """The reason a person recorded its break as known (watch_decisions.json, ``provider``)."""


class ProviderToday(BaseModel):
    """Does Planetary Computer still deliver what AquaLens's science assumes?"""

    checked: bool
    healthy: bool
    affects_aqualens: bool
    """True only when AquaLens's own results are wrong because of a failing clause."""
    clauses: list[ProviderClause] = []
    issue: LiveIssue | None = None


class UpstreamToday(BaseModel):
    """The newest Upstream Watch report (app.services.upstream_status)."""

    checked_at: str | None = None
    healthy: bool
    new_baselines: list[str] = []
    lakes: list[LiveLake]
    job_url: str
    issue: LiveIssue | None = None
    inbox_url: str | None = None
    """The go-ahead inbox issue: everything that waits for a person."""
    provider: ProviderToday | None = None
    """The data provider contract on the same scenes; None for reports from before it existed."""


class LiveRead(BaseModel):
    """The service watching itself (GET /api/v1/verified/live)."""

    upstream: UpstreamToday | None = None
    science: dict[str, Any]
    models: dict[str, Any]


class LifecycleStage(BaseModel):
    """One lifecycle stage as the daily report saw it (ci/lifecycle_report.py)."""

    id: str
    result: Literal["ok", "warn", "none"]
    last_run_at: str | None = None
    facts: list[str]
    links: list[dict[str, str]]


class LifecycleRead(BaseModel):
    """How the service is looked after (GET /api/v1/verified/lifecycle): every stage's last run,
    what waits for a person, the incidents on record and the pipelines' footprint, built once a day
    by CI from GitLab's own records."""

    generated_at: str
    project_url: str | None = None
    job_url: str | None = None
    main: dict[str, Any]
    release: dict[str, Any] | None = None
    production: dict[str, Any]
    stages: list[LifecycleStage]
    inbox: dict[str, Any]
    incidents: list[dict[str, Any]]
    pipelines_footprint: list[dict[str, Any]]
    jobs_scanned: int | None = None
