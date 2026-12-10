/**
 * TypeScript mirrors of the backend's Pydantic schemas.
 *
 * Keep this file in sync with `backend/app/schemas/*`. The CI e2e job
 * fails if the live OpenAPI schema drifts from this declaration.
 */

export type UUID = string;
export type ISODateTime = string;
export type ISODate = string;

export type GeoJSONPolygon = {
  type: "Polygon";
  coordinates: number[][][];
};

/** Water outline snapped from a tap (JRC Global Surface Water). Holes are islands. */
export type SurfaceWaterSnap = {
  geometry: GeoJSONPolygon;
  area_km2: number;
  /** Share of the outline's water that is water >= 90 % of the time (0-1); null from OpenStreetMap. */
  permanent_fraction: number | null;
  /** Tap-to-water distance in metres; 0 when the tap is on water. */
  distance_m: number;
  /** True when a large lake was clipped to a monitorable square. */
  clipped: boolean;
  eroded: boolean;
  threshold: number | null;
  /** Where the outline comes from: JRC Global Surface Water, or OpenStreetMap where JRC has none. */
  source?: "jrc_gsw" | "osm";
  source_items: string[];
  attribution: string;
  /** OpenStreetMap name of the water, else "Near <place>"; null when unknown. */
  name?: string | null;
};

export type GeoJSONPoint = {
  type: "Point";
  coordinates: [number, number];
};

export type WaterBody = {
  id: UUID;
  name: string;
  description: string | null;
  geometry: GeoJSONPolygon;
  centroid: GeoJSONPoint | null;
  area_km2: number | null;
  source: string | null;
  /** Supplies drinking water: ranked first for sampling, and its alerts stay on screen. */
  drinking_water_source: boolean;
  created_at: ISODateTime;
  updated_at: ISODateTime;
};

export type WaterBodyCreate = {
  name: string;
  description?: string | null;
  geometry: GeoJSONPolygon;
  source?: string | null;
  drinking_water_source?: boolean;
};

export type WaterBodyUpdate = {
  name?: string;
  description?: string | null;
  drinking_water_source?: boolean;
};

export type WaterBodyBulkDelete = {
  ids: UUID[];
};

export type WaterBodyBulkDeleteResult = {
  requested_count: number;
  deleted_count: number;
};

export type SessionStatus = "pending" | "processing" | "awaiting_evidence" | "complete" | "failed";

export type IndexName = "NDWI" | "MNDWI" | "NDTI" | "NDCI" | "NDVI" | "WRI";

export type SpectralIndex = {
  id: UUID;
  session_id: UUID;
  name: IndexName;
  /** null: not measurable over this water (one of its bands read at or below zero). */
  value: number | null;
  min_value: number | null;
  max_value: number | null;
  stddev: number | null;
  interpretation: string | null;
  bands: string[];
  sample_count: number | null;
  extra: Record<string, unknown> | null;
  created_at: ISODateTime;
};

export type WaterColor =
  "clear" | "blue" | "green" | "brown" | "yellow" | "red" | "black" | "other";

export type Odor =
  "none" | "earthy" | "musty" | "fishy" | "rotten" | "chemical" | "sewage" | "other";

export type FieldEvidence = {
  id: UUID;
  session_id: UUID;
  water_color: WaterColor;
  odor: Odor;
  algae_present: boolean;
  dead_fish_count: number;
  rainfall_mm: number;
  complaints_count: number;
  notes: string | null;
  photo_url: string | null;
  latitude: number | null;
  longitude: number | null;
  reporter_name: string | null;
  /** Counts in the score: sent with the operator key or an organisation key, or confirmed. */
  verified: boolean;
  created_at: ISODateTime;
};

export type EvidenceCreate = {
  water_color: WaterColor;
  odor: Odor;
  algae_present?: boolean;
  dead_fish_count?: number;
  rainfall_mm?: number;
  complaints_count?: number;
  notes?: string | null;
  latitude?: number | null;
  longitude?: number | null;
  reporter_name?: string | null;
};

export type RiskLevel = "low" | "medium" | "high";
export type Urgency = "routine" | "elevated" | "immediate";

export type RiskAssessment = {
  id: UUID;
  session_id: UUID;
  score: number;
  level: RiskLevel;
  urgency: Urgency;
  recommendation: string;
  reasoning: string;
  limitations: string;
  contributors: Record<string, number>;
  model_id: string;
  // Version of the public science that produced this score.
  science_version?: string;
  // Multi-agent layer additions. Both nullable for legacy sessions.
  // `field_brief` is a legacy JSON slot: old runs store FieldBrief,
  // newer runs may store Reporter summary payloads.
  agent_trace_id: UUID | null;
  field_brief: Record<string, unknown> | null;
  /** Earlier session whose explanation was reused because nothing had changed (no model call). */
  explanation_from: UUID | null;
  created_at: ISODateTime;
  updated_at: ISODateTime;
};

// ---------------------------------------------------------------------
// Agent trace + reporter summary (multi-agent layer)
// ---------------------------------------------------------------------

export type AgentName =
  "coordinator" | "scout" | "historian" | "analyst" | "reporter" | "field_liaison";

export type AgentToolCall = {
  name: string;
  arguments: Record<string, unknown>;
  result: unknown | null;
  error: string | null;
  latency_ms: number;
  started_at: string;
};

export type AgentRun = {
  schema_version: number;
  agent: AgentName | string;
  started_at: string;
  completed_at: string | null;
  latency_ms: number;
  tokens_in: number;
  tokens_out: number;
  tool_calls: AgentToolCall[];
  outputs: Record<string, unknown> | null;
  error: string | null;
};

export type AgentTrace = {
  id: UUID;
  session_id: UUID;
  coordinator_plan: {
    plan?: Array<{
      agent: AgentName | string;
      reason: string;
      budget?: { max_tool_calls?: number; max_seconds?: number };
    }>;
    rationale?: string;
    estimated_complexity?: "low" | "medium" | "high";
  };
  agent_runs: AgentRun[];
  total_tokens_in: number;
  total_tokens_out: number;
  total_latency_ms: number;
  gemini_model: string;
  created_at: ISODateTime;
  updated_at: ISODateTime;
  /** A later restatement changed the result these agents wrote about (scores 0-100). */
  superseded?: {
    from_version: string;
    to_version: string;
    old_score: number;
    new_score: number;
    old_level: string;
    new_level: string;
    restated_at: ISODateTime;
  } | null;
};

/** The daily Gemini budget for public runs (GET /health/ai-budget). */
export type AiBudget = {
  /** null: no limit. */
  calls_per_day: number | null;
  calls_today: number;
  ai_explanation_available: boolean;
  resets_at: ISODateTime;
};

export type AOIType = "water" | "mixed" | "land";

/**
 * Plain-English verdict shown to the citizen reading the session page.
 *
 * Produced by the Reporter agent when available, with deterministic
 * fallback server-side from risk + AOI classification + evidence.
 */
export type CitizenSummaryTone = "safe" | "caution" | "avoid" | "not_water" | "unknown";

/** A true-colour Sentinel-2 crop around the water (backend app.utils.scene_image). */
export type SceneImage = {
  url: string;
  /** minx, miny, maxx, maxy in degrees: where the picture sits, to draw the outline on it. */
  bbox: [number, number, number, number];
  width: number;
  height: number;
};

/** Where the algae is: the share of scored water at or above WHO alert levels 1 and 2, and the
 *  per-pixel map laid over the satellite picture (app.services.bloom). */
export type Bloom = {
  pixels: number;
  share_above_12: number;
  share_above_24: number;
  png_url?: string | null;
  /** minx, miny, maxx, maxy in degrees of the map, to place it on the picture. */
  bbox?: [number, number, number, number] | number[] | null;
};

export type ActivityVerdict = "ok" | "care" | "avoid" | "treat";

/** What a reading means for one everyday use of the water (swim, pets, fish, drink). */
export type CitizenActivity = {
  key: "swim" | "pets" | "fish" | "drink";
  label: string;
  verdict: ActivityVerdict;
  text: string;
};

export type CitizenSummary = {
  tone: CitizenSummaryTone;
  headline: string;
  bottom_line: string;
  safety_for_humans: string;
  safety_for_pets_and_kids: string;
  what_we_could_not_check: string;
  citations: Array<{
    title: string | null;
    uri: string;
    published_at: string | null;
  }>;
  /** Absent on summaries stored before activities existed. */
  activities?: CitizenActivity[];
};

export type MonitoringSessionDetail = {
  id: UUID;
  water_body: WaterBody;
  start_date: ISODate;
  end_date: ISODate;
  max_cloud_cover: number;
  status: SessionStatus;
  status_message: string | null;
  scene_id: string | null;
  scene_capture_date: ISODateTime | null;
  scene_cloud_cover: number | null;
  scene_provider: string | null;
  scene_thumbnail_url: string | null;
  /** True-colour picture of the water from the scene used (null without a real Sentinel-2 scene). */
  scene_image?: SceneImage | null;
  scene_metadata: Record<string, unknown> | null;
  water_fraction: number | null;
  aoi_type: AOIType | null;
  /** How well the satellite saw the water; null on assessments made before October 2026. */
  quality?: Confidence | null;
  /** Where the algae is (None until the pipeline finishes, or without scored water). */
  bloom?: Bloom | null;
  indices: SpectralIndex[];
  evidence: FieldEvidence[];
  risk: RiskAssessment | null;
  citizen_summary: CitizenSummary | null;
  report_id: UUID | null;
  // Corrections of this assessment after science changes, newest first.
  restatements?: Restatement[];
  created_at: ISODateTime;
  updated_at: ISODateTime;
  /** Measured carbon, energy and water of this assessment; null until it finishes. */
  footprint?: Footprint | null;
};

export type MonitoringSessionListItem = {
  id: UUID;
  water_body_id: UUID;
  water_body_name: string;
  water_body_latitude: number | null;
  water_body_longitude: number | null;
  start_date: ISODate;
  end_date: ISODate;
  status: SessionStatus;
  risk_level: RiskLevel | null;
  risk_score: number | null;
  /** "insufficient": too little clear water to score; the client then clears level and score. */
  confidence?: ConfidenceLevel | null;
  scene_capture_date: ISODateTime | null;
  /** Cloud over the whole Sentinel-2 tile (%); null without a scene. */
  scene_cloud_cover?: number | null;
  scene_image?: SceneImage | null;
  /** The newest restatement, when a science fix moved this assessment's published result. */
  restated?: RestatementBrief | null;
  created_at: ISODateTime;
  updated_at: ISODateTime;
};

export type RestatementBrief = {
  from_version: string;
  to_version: string;
  old_score: number;
  old_level: RiskLevel | string;
  new_level: RiskLevel | string;
  at: ISODateTime;
};

export type ConfidenceLevel = "high" | "medium" | "low" | "insufficient";

/** How well the satellite saw the water. Never part of the score (app.services.confidence). */
export type Confidence = {
  level: ConfidenceLevel;
  reasons: string[];
  water_pixels: number;
  scored_pixels: number;
  water_fraction: number;
  cloud_fraction: number | null;
  swir_water_p50: number | null;
  /** 90 % interval of the satellite hazard (0-1), before field evidence. */
  hazard_ci: [number, number] | null;
  /** Experimental chlorophyll-a estimate (Mishra & Mishra 2012), µg/L. */
  chla_ug_l: number | null;
};

/** What POST /sessions answers: the assessment, and whether it is an existing one of the same
 *  newest scene (200 with X-AquaLens-Reused) rather than a new run (201). */
export type CreatedSession = MonitoringSessionDetail & { reused: boolean };

export type SessionCreatePayload = {
  water_body_id?: UUID;
  /** Run even when the newest scene for this window was already assessed for this water body. */
  force?: boolean;
  new_water_body?: {
    name: string;
    description?: string | null;
    geometry: GeoJSONPolygon;
    source?: string;
    drinking_water_source?: boolean;
  };
  start_date?: ISODate;
  end_date?: ISODate;
  max_cloud_cover?: number;
};

export type BackendErrorBody = {
  detail:
    | string
    | Array<{ loc: (string | number)[]; msg: string; type: string }>
    | { message: string; [key: string]: unknown };
};

// --- Physical drivers around an assessment -----------------------------------------------

export type SessionDrivers = {
  reference_date: string;
  rainfall: {
    end: string;
    daily: { day: string; mm: number | null }[];
    total_mm: number;
    days_with_data: number;
    source: string;
  } | null;
  water_temperature: {
    celsius: number;
    celsius_p10: number;
    celsius_p90: number;
    pixels: number;
    scene_id: string;
    platform: string;
    acquired: string;
    days_from_scene: number;
    source: string;
  } | null;
  /** ESA WorldCover shares in a 1 km ring around the water; absent on older API responses. */
  land_use?: {
    shares: Record<string, number>;
    pressure_share: number;
    land_pixels: number;
    ring_m: number;
    source: string;
  } | null;
  notes: {
    driver: "rainfall" | "temperature" | "land_use";
    level: "info" | "watch";
    text: string;
  }[];
  unavailable: Record<string, string>;
};

// ---------------------------------------------------------------------
// Public restatements (science corrections of past assessments)
// ---------------------------------------------------------------------

export type Restatement = {
  id: UUID;
  session_id: UUID;
  from_version: string;
  to_version: string;
  old_score: number;
  new_score: number;
  old_level: RiskLevel;
  new_level: RiskLevel;
  reason: string;
  release_url: string | null;
  scene_id: string | null;
  created_at: ISODateTime;
};

// --- Public verification (/verified) ------------------------------------------------------

export type InvariantCheck = {
  name: string;
  passed: boolean;
  value: number | null;
  threshold: number | null;
  detail: string;
  /** Failing, but listed in the governed known-violations file with a reason. */
  known: boolean;
  reason: string | null;
};

export type ReferenceSite = {
  id: string;
  name: string;
  kind: string;
  lon: number;
  lat: number;
  item_id: string;
  processing_baseline: string | null;
  score: number | null;
  level: string;
  water_fraction: number | null;
  invariants: InvariantCheck[];
  regressions: string[];
};

export type EarthTruthStatus = "pass" | "known" | "moved" | "fail";

export type EarthTruthRun = {
  status: EarthTruthStatus;
  checked_at: ISODateTime;
  runtime_ms: number;
  summary: {
    sites: number;
    invariant_failures: number;
    new_violations: string[];
    known_violations: string[];
    resolved_known_violations: string[];
    sites_with_regressions: number;
    status: EarthTruthStatus;
    exit_code: number;
    passed: boolean;
  };
  sites: ReferenceSite[];
  cross_baseline: InvariantCheck[];
};

export type VerifiedReport = {
  build: { version: string; revision: string | null; science_version: string };
  earth_truth: EarthTruthRun;
  restatements: { total: number; latest: Restatement[] };
  footprint: FootprintDigest | null;
  lab_truth: LabTruth | null;
  lab_truth_out_of_sample?: OutOfSampleLabTruth | null;
  /** The approval ledger of each release, newest first (ci/approval_ledger.py). */
  approvals: LedgerSummary[];
  sources: { name: string; role: string; licence: string; url: string }[];
};

// --- Approval ledgers (/verified/releases/[version]) ----------------------------------------

export type LedgerRule = {
  id: string;
  text: string;
  checked: number;
  status: "pass" | "fail" | "pending";
  failures: string[];
};

export type LedgerSummary = {
  version: string;
  tag: string;
  built_at: string;
  /** SHA-256 at the end of the chain: it covers every entry. */
  head: string;
  ok: boolean;
  counts: {
    merge_requests: number;
    person_entries: number;
    agent_entries: number;
    agents_started: number;
    agent_commits: number;
  };
  rules: LedgerRule[];
  commit: string;
  previous_tag: string | null;
  /** The API re-checked every entry's hash and the chain when it loaded the ledger. */
  chain_intact: boolean;
  /** Each science fix of the release, from its evidence issue to the release, newest first. */
  loops?: ScienceLoop[];
};

export type LifecycleStage =
  "plan" | "create" | "verify" | "secure" | "govern" | "release" | "deploy" | "monitor";

export type LoopStep = {
  stage: LifecycleStage | string;
  kind: string;
  at: string;
  actor: string;
  actor_type: "person" | "agent";
  agent?: string | null;
  summary: string;
  url: string;
};

/** One science fix from its evidence issue to the release (app.services.ledgers.loops). */
export type ScienceLoop = {
  mr: string;
  /** What the loop fixed: a science defect, or security findings (app.services.ledgers.loops). */
  kind?: "science" | "security";
  mr_url: string;
  issue?: string | null;
  issue_url?: string | null;
  title: string;
  opened_at: string;
  merged_at: string;
  released_at?: string | null;
  hours_to_merge?: number | null;
  hours_to_release?: number | null;
  go_aheads: number;
  agent_runs: number;
  /** SCI for AI of the fix's agent sessions, when collected (app.green.agents). */
  agent_footprint?: AgentFootprint | null;
  agent_commits: number;
  person_actions: number;
  steps: LoopStep[];
};

export type AgentFootprint = {
  sessions: number;
  of_runs: number;
  calls: number;
  tokens: { input: number; cache_write: number; cache_read: number; output: number };
  runner_seconds: number;
  energy_wh: Interval;
  co2e_g: Interval;
  water_ml: Interval;
  model_share: number;
};

export type LedgerEntryKind =
  | "issue-opened"
  | "mr-opened"
  | "commits"
  | "person-note"
  | "agent-note"
  | "agent-started"
  | "ready"
  | "review-request"
  | "approval"
  | "status"
  | "assignment"
  | "label"
  | "job"
  | "merged"
  | "published";

export type LedgerEntry = {
  kind: LedgerEntryKind;
  /** "!68" (merge request), "#7" (issue) or "release". */
  subject: string;
  at: string;
  actor: string;
  actor_type: "person" | "agent";
  summary: string;
  url: string;
  /** The GitLab API path this entry was read from. */
  api: string;
  sha256: string;
  chain: string;
  agent?: string | null;
  job?: string | null;
  status?: string | null;
  commit?: string | null;
  head?: string | null;
  finished_at?: string | null;
  body_sha256?: string | null;
  commits?: { id: string; at: string; agent: string | null }[] | null;
};

export type Ledger = LedgerSummary & {
  science_owners: string[];
  links: Record<string, string[]>;
  entries: LedgerEntry[];
};

// --- Measured footprint of one assessment ---------------------------------------------------

export type Interval = { median: number; p5: number; p95: number };

export type Footprint = {
  co2e_g: Interval;
  energy_wh: Interval;
  water_ml: Interval;
  compute_co2e_g: number;
  llm_co2e_g: number;
  embodied_co2e_g: number;
  /** The imagery bytes pulled from the data provider, charged with SWDM v4 (receipts from method 1.1.0 on). */
  transfer_co2e_g?: number;
  /** Bytes decoded from the provider's files for this assessment; 0 when the scene cut came from the cache. */
  provider_bytes?: number;
  llm_calls: number;
  llm_tokens: number | null;
  cpu_seconds: number;
  wall_seconds: number;
  region: string;
  grid_g_per_kwh: number;
  method: string;
  method_version: string;
  sources: string[];
};

/** Service-wide footprint on /verified: totals over every receipt, typical values over the
 * most recent `window` assessments, and that window as a series (oldest first). */
export type FootprintDigest = {
  assessments: number;
  total_co2e_g: number;
  total_energy_wh: number;
  total_water_ml: number;
  window: number;
  median_co2e_g: number;
  p10_co2e_g: number;
  p90_co2e_g: number;
  median_energy_wh: number;
  median_water_ml: number;
  median_llm_tokens: number | null;
  llm_share: number;
  region: string;
  grid_g_per_kwh: number;
  method: string;
  method_version: string;
  recent: { at: ISODateTime; co2e_g: number; llm_calls: number; llm_tokens: number | null }[];
};

/** Whether watch alerts are available, and the server key browsers subscribe with. */
export type WatchConfig = {
  enabled: boolean;
  public_key: string | null;
  email_enabled?: boolean;
};

/** Sampling-priority planner: where a lab sample is most likely to change the risk band. */
export type SamplingPriority = {
  water_body_id: UUID;
  water_body: string;
  drinking_water_source: boolean;
  session_id: UUID;
  /** null when the satellite saw too little clear water to score. */
  score: number | null;
  level: RiskLevel | "insufficient";
  days_since_look: number;
  sigma: number;
  p_other_band: number;
  weight: number;
  priority: number;
  reason: string;
};

export type SamplingPlan = {
  priorities: SamplingPriority[];
  water_bodies_considered: number;
  assumptions: {
    sigma_default_points: number;
    drift_points_per_day: number;
    history: number;
    drinking_water_weight: number;
    calibration?: string;
    note: string;
  };
};

/** NOAA lab truth on /verified: AquaLens vs water samples analysed in a lab (app.science.noaa). */
export type LabTruthBlock = {
  n: number;
  /** Median lab chlorophyll-a of the block's samples (GLORIA regions). */
  median_lab_chla_ug_l?: number | null;
  spearman_rho: number | null;
  ci95: [number, number] | null;
  chla_estimate: {
    median_abs_error_ug_l: number;
    median_bias_ug_l: number;
    who_band_agreement: number;
  } | null;
  /** The public risk level against the lab's WHO band: alerts caught and false alarms. */
  risk_level?: {
    who_band_agreement: number;
    alert_level_1_or_above: number;
    of_those_flagged_medium_or_high: number;
    below_alert_level_1: number;
    of_those_flagged_medium_or_high_anyway: number;
    /** Share of medium or high flags that were at the WHO alert level (null without flags). */
    alert_precision?: number | null;
    /** Share of alert-level samples flagged medium or high. */
    alert_recall?: number | null;
  } | null;
  microcystin_at_or_above_epa: number;
  of_those_flagged_medium_or_high: number;
};

/** The sampling planner's uncertainty, measured against the NOAA samples (app.science.planner_calibration). */
export type PlannerCalibration = {
  sigma_at_look_points: number;
  drift_points_per_day: number;
  look_n: number;
  lab_pairs: number;
  component: string;
  limits: string;
};

/** One guess of the later sample's WHO band: how often right, with its interval and error. */
export type ForecastBlock = {
  rate: number | null;
  ci95: [number, number] | null;
  median_abs_error_ug_l: number;
};

/** The persistence forecast checked against consecutive lab samples at one station. */
export type ForecastCheck = {
  pairs: number;
  stations?: number;
  gap_days_median?: number;
  /** The pairing window in days, [shortest, longest]. */
  window_days?: [number, number];
  persistence?: ForecastBlock;
  lab_persistence?: ForecastBlock;
  nowcast?: ForecastBlock;
  /** Persistence minus the lab's own last result, bootstrapped over the same pairs. */
  persistence_minus_lab?: { difference: number; ci95: [number, number] };
};

/** Survey days in the lab data: was the station AquaLens scores highest where the lab found the
 * worst water? (app.science.sampling_backtest) */
export type SampleFirst = {
  days: number;
  stations_per_day?: number | null;
  top_pick_at_alert_level?: { rate: number; ci95: [number, number] } | null;
  random_pick_at_alert_level?: number | null;
  top_pick_is_worst?: { rate: number; ci95: [number, number] } | null;
  random_pick_is_worst?: number | null;
  /** Mean samples per survey day to reach the worst station: AquaLens's order vs a random one. */
  samples_to_worst?: SampleCount | null;
  samples_to_alert?: SampleCount | null;
  /** Share of survey days the worst station is among the first k samples (k = 1, 2, …). */
  worst_within?: { k: number[]; aqualens: number[]; random: number[] } | null;
  /** Samples a day each order needs to catch the worst station on `coverage` of days. */
  budget?: {
    coverage: number;
    aqualens: number | null;
    random: number | null;
    saved_ci95?: [number, number] | null;
  } | null;
  /** Lab price used to put samples saved in money (ELISA microcystin test, US$). */
  usd_per_sample?: number | null;
  alert_ug_l?: number | null;
};

export type SampleCount = {
  aqualens: number;
  random: number;
  saved: number;
  saved_ci95: [number, number];
};

/** Lab chlorophyll-a from lakes and rivers that no AquaLens choice was made on (GLORIA). */
export type OutOfSampleLabTruth = {
  overall: LabTruthBlock;
  by_era: Record<string, LabTruthBlock>;
  by_year?: Record<string, LabTruthBlock>;
  sample_first?: SampleFirst | null;
  by_region: Record<string, LabTruthBlock>;
  samples_considered: number;
  countries: string[];
  places: number;
  first_sample: string;
  last_sample: string;
  source: string;
  url: string;
  licence: string;
};

export type LabTruth = {
  overall: LabTruthBlock;
  by_era: Record<string, LabTruthBlock>;
  /** Year by year (the sample's year), to show whether the agreement holds over time. */
  by_year?: Record<string, LabTruthBlock>;
  sample_first?: SampleFirst | null;
  /** Can the last look say what the next sample will be? Persistence against the lab. */
  forecast?: ForecastCheck | null;
  epa_microcystin_ug_l: number;
  first_sample: string;
  last_sample: string;
  planner_calibration?: PlannerCalibration | null;
};

// --- Monthly satellite trend (app.services.trend) ----------------------------------------

export type MonthLook = {
  month: ISODate;
  scene_date: ISODate;
  scene_id: string;
  score: number;
  level: RiskLevel;
  chla_ug_l: number | null;
  confidence: ConfidenceLevel;
};

export type SatelliteTrend = {
  months: { month: ISODate; look: MonthLook | null }[];
  summary: {
    months_seen: number;
    months: number;
    persistence: number | null;
    peak_month: ISODate | null;
    slope_per_year: number | null;
    direction: "rising" | "falling" | "stable" | null;
    direction_note: string | null;
  };
  method: string;
};

/** The service watching itself (GET /api/v1/verified/live). */
export type LiveLake = {
  site: string;
  acquired?: string | null;
  baseline?: string | null;
  level?: string | null;
  skipped?: string | null;
  error?: string | null;
  /** `known`: the reason a person recorded it as a known condition of the lake. */
  failing: { check: string; value: number; limit: number; known?: string | null }[];
};

/** The data provider contract (app.science.provider_contract), one entry per clause. */
export type ProviderClause = {
  name: string;
  /** "break": the provider no longer delivers what AquaLens assumes; "info": information only. */
  severity: "break" | "info" | string;
  expected: string;
  detail: string;
  /** How many watched lakes passed it. */
  passing: number;
  /** How many watched lakes it could not be read on (neither a pass nor a break). */
  unread?: number;
  failing: { site: string; scene?: string | null; observed: string }[];
  /** The reason a person recorded its break as known. */
  known?: string | null;
};

export type ProviderToday = {
  checked: boolean;
  healthy: boolean;
  /** True only when AquaLens's own results are wrong because of a failing clause. */
  affects_aqualens: boolean;
  clauses: ProviderClause[];
  issue?: { iid: number; title: string; url: string } | null;
};

export type LiveReport = {
  upstream: {
    checked_at?: string | null;
    healthy: boolean;
    new_baselines: string[];
    lakes: LiveLake[];
    job_url: string;
    issue?: { iid: number; title: string; url: string } | null;
    inbox_url?: string | null;
    provider?: ProviderToday | null;
  } | null;
  science: {
    window_days: number;
    recent: { n: number; by_level: Record<string, number>; insufficient_share: number | null };
    previous: { n: number; by_level: Record<string, number>; insufficient_share: number | null };
    status: "ok" | "degraded" | "too_few" | string;
  };
  models: { status: string; models: { name: string; available: boolean | null }[] };
};

// --- Lifecycle report (/verified/lifecycle) -------------------------------------------------

export type LifecycleLink = { title: string; url: string };

/** One lifecycle stage as the daily report saw it (ci/lifecycle_report.py). */
export type LifecycleStageReport = {
  id:
    | "plan"
    | "create"
    | "verify"
    | "package"
    | "secure"
    | "release"
    | "configure"
    | "monitor"
    | "govern"
    | string;
  result: "ok" | "warn" | "none";
  last_run_at: string | null;
  facts: string[];
  links: LifecycleLink[];
};

export type LifecycleInboxItem = {
  kind: string;
  ref: string;
  url: string;
  title: string;
  next: string;
};

export type LifecycleIncident = {
  when: string;
  what: string;
  found_by: string;
  done: string;
  changed: string;
  links: LifecycleLink[];
};

/** How the service is looked after, built once a day by CI from GitLab's own records. */
export type LifecycleReport = {
  generated_at: string;
  project_url?: string | null;
  job_url?: string | null;
  main: {
    sha: string | null;
    status: string;
    url: string | null;
    green_since: string | null;
    failing_issue: LifecycleLink | null;
  };
  release: {
    version: string;
    tag: string;
    built_at: string;
    ok: boolean;
    counts: Record<string, number>;
    rules_pass: number;
    rules: number;
  } | null;
  production: { deployed: boolean };
  stages: LifecycleStageReport[];
  inbox: { url: string | null; updated_at: string | null; items: LifecycleInboxItem[] };
  incidents: LifecycleIncident[];
  pipelines_footprint: {
    pipeline_id: number | null;
    finished_at: string | null;
    sci_g: number;
    energy_joules: number | null;
    url: string | null;
  }[];
  jobs_scanned?: number | null;
};

/** A line of the watcher's own: an alert when the score (0-100) or the chlorophyll estimate
 *  (µg/L) crosses it, in either direction. */
export type WatchThreshold = { metric: "score" | "chla"; value: number };

// --- A utility's own lab samples (/water-bodies/{id}/lab-samples, /lab-match) ------------------

export type LabSample = {
  id: UUID;
  water_body_id: UUID;
  sampled_at: ISODateTime;
  chla_ug_l: number;
  latitude: number | null;
  longitude: number | null;
  station: string | null;
  source: string | null;
  created_at: ISODateTime;
};

export type LabPair = {
  sample_id: UUID;
  sampled_at: ISODateTime;
  lab: number;
  station: string | null;
  satellite: number | null;
  session_id: UUID | null;
  days_apart: number | null;
  lab_band: string;
  satellite_band: string | null;
  same_band: boolean | null;
};

export type LabMatchUp = {
  samples: number;
  paired: number;
  same_band: number;
  same_band_share: number | null;
  median_difference_ug_l: number | null;
  window_days: number;
  pairs: LabPair[];
};

/** What the next sample is likely to be: the last look carried forward, with its reliability. */
export type WaterBodyForecast = {
  latest: { session_id: UUID; captured_at: string; chla_ug_l: number; band: string } | null;
  statement: string;
  check: ForecastCheck | null;
  own: { pairs: number; hits: number; rate: number | null };
  window_days: [number, number];
};

/** An organisation's API key (operator only; the key itself is shown once, when issued). */
export type ApiKey = {
  id: string;
  organisation: string;
  key_prefix: string;
  assessments_per_hour: number;
  created_at: string;
  last_used_at: string | null;
  revoked_at: string | null;
};

export type ApiKeyIssued = ApiKey & { key: string };
