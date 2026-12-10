import { env } from "@/lib/env";
import { getOperatorKey } from "@/lib/operator-key";
import type {
  AgentTrace,
  CreatedSession,
  AiBudget,
  BackendErrorBody,
  EvidenceCreate,
  FieldEvidence,
  LabMatchUp,
  WaterBodyForecast,
  LabSample,
  Ledger,
  WaterBodyBulkDelete,
  WaterBodyBulkDeleteResult,
  MonitoringSessionDetail,
  Restatement,
  MonitoringSessionListItem,
  SatelliteTrend,
  SessionCreatePayload,
  SessionDrivers,
  SpectralIndex,
  SurfaceWaterSnap,
  RiskAssessment,
  UUID,
  SamplingPlan,
  VerifiedReport,
  LiveReport,
  LifecycleReport,
  ApiKey,
  ApiKeyIssued,
  WatchConfig,
  WatchThreshold,
  WaterBody,
  WaterBodyCreate,
  WaterBodyUpdate,
} from "@/lib/api-types";

/** A readable sentence for an API error body: its text, or the first rule a field broke. */
export function describeDetail(detail: BackendErrorBody["detail"] | undefined): string | null {
  if (typeof detail === "string") return detail;
  if (detail && !Array.isArray(detail) && typeof detail.message === "string") return detail.message;
  const first = Array.isArray(detail) ? detail[0] : undefined;
  if (!first?.msg) return null;
  const field = first.loc
    .filter((part) => part !== "body" && part !== "query" && part !== "path")
    .join(" ")
    .replaceAll("_", " ");
  return field ? `${field}: ${first.msg}` : first.msg;
}

export class BackendError extends Error {
  readonly status: number;
  readonly detail: BackendErrorBody["detail"] | undefined;

  constructor(status: number, detail: BackendErrorBody["detail"] | undefined, message: string) {
    super(message);
    this.name = "BackendError";
    this.status = status;
    this.detail = detail;
  }
}

const OWNER_STORAGE_KEY = "aqualens.ownerKey";

export function ownerKey(): string | null {
  if (typeof window === "undefined") return null;
  try {
    const existing = window.localStorage.getItem(OWNER_STORAGE_KEY);
    if (existing && existing.length >= 16) return existing;
    const bytes = new Uint8Array(32);
    window.crypto.getRandomValues(bytes);
    let binary = "";
    for (const byte of bytes) binary += String.fromCharCode(byte);
    const key = btoa(binary).replaceAll("+", "-").replaceAll("/", "_").replaceAll("=", "");
    window.localStorage.setItem(OWNER_STORAGE_KEY, key);
    return key;
  } catch {
    return null;
  }
}

export function ownerHeaders(): Headers {
  const headers = new Headers();
  const key = ownerKey();
  if (key) headers.set("X-Owner-Key", key);
  return headers;
}

/** Fetch a file that needs the owner key, then open or download it. */
export async function openOwnedFile(url: string): Promise<void> {
  const response = await fetch(url, { headers: ownerHeaders() });
  if (!response.ok) return;
  const blob = await response.blob();
  const objectUrl = URL.createObjectURL(blob);
  const opened = window.open(objectUrl, "_blank", "noopener,noreferrer");
  if (!opened) {
    const link = document.createElement("a");
    link.href = objectUrl;
    link.download = "";
    document.body.appendChild(link);
    link.click();
    link.remove();
  }
  window.setTimeout(() => URL.revokeObjectURL(objectUrl), 60_000);
}

/** Sends a request; throws BackendError when it fails, null for an allowed 404. */
async function send(
  path: string,
  init: RequestInit & { json?: unknown; allow404?: boolean } = {},
): Promise<Response | null> {
  const { json, headers, allow404, ...rest } = init;
  const url = `${env.NEXT_PUBLIC_API_URL}${path}`;
  const finalHeaders = ownerHeaders();
  if (headers) {
    new Headers(headers).forEach((value, name) => finalHeaders.set(name, value));
  }
  // Only changes carry the operator key; reads never need it.
  const operatorKey = (rest.method ?? "GET").toUpperCase() === "GET" ? null : getOperatorKey();
  if (operatorKey && !finalHeaders.has("authorization")) {
    finalHeaders.set("authorization", `Bearer ${operatorKey}`);
  }
  let body = rest.body;
  if (json !== undefined) {
    finalHeaders.set("content-type", "application/json");
    body = JSON.stringify(json);
  }

  const response = await fetch(url, { ...rest, headers: finalHeaders, body });
  // ``allow404`` lets endpoints that legitimately return 404 (no trace for legacy sessions)
  // surface ``null`` to the caller instead of throwing.
  if (allow404 && response.status === 404) return null;
  if (!response.ok) {
    let parsed: BackendErrorBody | undefined;
    try {
      parsed = (await response.json()) as BackendErrorBody;
    } catch {
      parsed = undefined;
    }
    const message = describeDetail(parsed?.detail) ?? `${response.statusText} (${response.status})`;
    throw new BackendError(response.status, parsed?.detail, message);
  }
  return response;
}

async function request<T>(
  path: string,
  init: RequestInit & { json?: unknown; allow404?: boolean } = {},
): Promise<T> {
  const response = await send(path, init);
  if (response === null) return null as unknown as T;
  if (response.status === 204) return undefined as unknown as T;
  return (await response.json()) as T;
}

/** One page of a list, with the number of rows in all (the API's X-Total-Count). */
export type Page<T> = { items: T[]; total: number };

async function requestPage<T>(path: string): Promise<Page<T>> {
  const response = (await send(path)) as Response;
  const items = (await response.json()) as T[];
  const total = Number(response.headers.get("x-total-count"));
  return { items, total: Number.isFinite(total) && total >= items.length ? total : items.length };
}

/** The largest page the list endpoints serve. */
export const MAX_PAGE = 500;

/** Every row of a list, a page at a time (bounded, so a wrong total cannot loop for ever). */
async function requestAll<T>(path: string): Promise<T[]> {
  const join = path.includes("?") ? "&" : "?";
  const all: T[] = [];
  for (let offset = 0; offset < 100 * MAX_PAGE; offset += MAX_PAGE) {
    const page = await requestPage<T>(`${path}${join}limit=${MAX_PAGE}&offset=${offset}`);
    all.push(...page.items);
    if (page.items.length < MAX_PAGE || all.length >= page.total) break;
  }
  return all;
}

export type SessionListParams = {
  water_body_id?: UUID;
  /** Only each water body's newest completed assessment. */
  latest?: boolean;
  limit?: number;
  offset?: number;
};

function sessionsPath(params?: SessionListParams): string {
  const search = new URLSearchParams();
  if (params?.water_body_id) search.set("water_body_id", params.water_body_id);
  if (params?.latest) search.set("latest", "true");
  if (params?.limit) search.set("limit", String(params.limit));
  if (params?.offset) search.set("offset", String(params.offset));
  const qs = search.toString();
  return `/api/v1/sessions${qs ? `?${qs}` : ""}`;
}

export const api = {
  health: () => request<{ status: string }>("/api/v1/health"),
  /** Whether a new public assessment gets the AI explanation today. */
  getAiBudget: () => request<AiBudget>("/api/v1/health/ai-budget"),

  /** Every water body (the list endpoint pages at 500). */
  listWaterBodies: () => requestAll<WaterBody>("/api/v1/water-bodies"),
  createWaterBody: (payload: WaterBodyCreate) =>
    request<WaterBody>("/api/v1/water-bodies", { method: "POST", json: payload }),
  getWaterBody: (id: UUID) => request<WaterBody>(`/api/v1/water-bodies/${id}`),
  getTrend: (id: UUID, months = 12) =>
    request<SatelliteTrend>(`/api/v1/water-bodies/${id}/trend?months=${months}`),
  updateWaterBody: (id: UUID, payload: WaterBodyUpdate) =>
    request<WaterBody>(`/api/v1/water-bodies/${id}`, { method: "PATCH", json: payload }),
  deleteWaterBody: (id: UUID) => request<void>(`/api/v1/water-bodies/${id}`, { method: "DELETE" }),
  bulkDeleteWaterBodies: (payload: WaterBodyBulkDelete) =>
    request<WaterBodyBulkDeleteResult>("/api/v1/water-bodies/bulk-delete", {
      method: "POST",
      json: payload,
    }),

  createSession: async (payload: SessionCreatePayload): Promise<CreatedSession> => {
    // 200 means the newest scene was already assessed and that assessment is returned; 201 a run.
    const response = await send("/api/v1/sessions", { method: "POST", json: payload });
    const session = (await response!.json()) as MonitoringSessionDetail;
    return { ...session, reused: response!.status === 200 };
  },
  listSessions: (params?: SessionListParams) =>
    request<MonitoringSessionListItem[]>(sessionsPath(params)).then((items) =>
      items.map(withoutUnscoredLevel),
    ),
  /** One page of assessments with the total, for lists that page. */
  listSessionsPage: (params: SessionListParams) =>
    requestPage<MonitoringSessionListItem>(sessionsPath(params)).then((page) => ({
      ...page,
      items: page.items.map(withoutUnscoredLevel),
    })),
  /** Every assessment of a list (e.g. one water body's whole history), a page at a time. */
  listAllSessions: (params: Omit<SessionListParams, "limit" | "offset">) =>
    requestAll<MonitoringSessionListItem>(sessionsPath(params)).then((items) =>
      items.map(withoutUnscoredLevel),
    ),
  /** Each water body's newest completed assessment, however many there are. */
  listLatestSessions: () =>
    requestAll<MonitoringSessionListItem>("/api/v1/sessions?latest=true").then((items) =>
      items.map(withoutUnscoredLevel),
    ),
  getSession: (id: UUID) => request<MonitoringSessionDetail>(`/api/v1/sessions/${id}`),
  /** The whole public log of restated assessments, newest first. */
  listRestatements: () => requestAll<Restatement>("/api/v1/restatements"),
  /** Failed runs only; the API refuses to delete a completed assessment. */
  deleteFailedSession: (id: UUID) => request<void>(`/api/v1/sessions/${id}`, { method: "DELETE" }),
  getIndices: (id: UUID) => request<SpectralIndex[]>(`/api/v1/sessions/${id}/indices`),
  getRisk: (id: UUID) => request<RiskAssessment | null>(`/api/v1/sessions/${id}/risk`),
  getAgentTrace: (id: UUID) =>
    request<AgentTrace | null>(`/api/v1/sessions/${id}/trace`, { allow404: true }),

  submitEvidence: (id: UUID, payload: EvidenceCreate, photo?: File | null) => {
    const form = new FormData();
    form.set("payload", JSON.stringify(payload));
    if (photo) form.set("photo", photo);
    return request<FieldEvidence>(`/api/v1/sessions/${id}/evidence`, {
      method: "POST",
      body: form,
    });
  },
  listEvidence: (id: UUID) => request<FieldEvidence[]>(`/api/v1/sessions/${id}/evidence`),
  // Operator only: count an unverified observation in the score, or remove one.
  confirmEvidence: (id: UUID, evidenceId: UUID) =>
    request<FieldEvidence>(`/api/v1/sessions/${id}/evidence/${evidenceId}/confirm`, {
      method: "POST",
    }),
  deleteEvidence: (id: UUID, evidenceId: UUID) =>
    request<void>(`/api/v1/sessions/${id}/evidence/${evidenceId}`, { method: "DELETE" }),

  getVerified: () => request<VerifiedReport>("/api/v1/verified"),
  getLive: () => request<LiveReport>("/api/v1/verified/live"),
  getLifecycle: () => request<LifecycleReport>("/api/v1/verified/lifecycle"),
  // Organisation API keys: operator only, so the list sends the operator key too.
  listApiKeys: (operatorKey: string) =>
    request<ApiKey[]>("/api/v1/api-keys", { headers: { authorization: `Bearer ${operatorKey}` } }),
  issueApiKey: (organisation: string, assessmentsPerHour: number) =>
    request<ApiKeyIssued>("/api/v1/api-keys", {
      method: "POST",
      json: { organisation, assessments_per_hour: assessmentsPerHour },
    }),
  revokeApiKey: (id: string) =>
    request<ApiKey>(`/api/v1/api-keys/${encodeURIComponent(id)}`, { method: "DELETE" }),
  getLedger: (version: string) =>
    request<Ledger>(`/api/v1/verified/releases/${encodeURIComponent(version)}`),
  /** Outline of the water body under (or within 1 km of) a point; null when there is none. */
  snapToWater: (lng: number, lat: number, init?: { signal?: AbortSignal }) =>
    request<SurfaceWaterSnap | null>(
      `/api/v1/surface-water/snap?lon=${lng.toFixed(5)}&lat=${lat.toFixed(5)}`,
      { allow404: true, signal: init?.signal },
    ),
  getDrivers: (id: UUID) => request<SessionDrivers>(`/api/v1/sessions/${id}/drivers`),
  reportUrl: (id: UUID) => `${env.NEXT_PUBLIC_API_URL}/api/v1/sessions/${id}/report`,
  getSamplingPlan: (limit = 5) => request<SamplingPlan>(`/api/v1/planner?limit=${limit}`),
  listLabSamples: (id: UUID) => request<LabSample[]>(`/api/v1/water-bodies/${id}/lab-samples`),
  uploadLabSamples: (id: UUID, csv: string) =>
    request<{ added: number; skipped: number; total: number }>(
      `/api/v1/water-bodies/${id}/lab-samples`,
      {
        method: "POST",
        json: { csv },
      },
    ),
  deleteLabSample: (id: UUID, sampleId: UUID) =>
    request<void>(`/api/v1/water-bodies/${id}/lab-samples/${sampleId}`, { method: "DELETE" }),
  labMatch: (id: UUID) => request<LabMatchUp>(`/api/v1/water-bodies/${id}/lab-match`),
  forecast: (id: UUID) => request<WaterBodyForecast>(`/api/v1/water-bodies/${id}/forecast`),
  getWatchConfig: () => request<WatchConfig>("/api/v1/watch/config"),
  watchWaterBody: (id: UUID, subscription: PushSubscriptionJSON) =>
    request<{ watching: boolean }>(`/api/v1/water-bodies/${id}/watch`, {
      method: "POST",
      json: subscription,
    }),
  watchByEmail: (id: UUID, email: string, threshold?: WatchThreshold | null) =>
    request<{ status: string }>(`/api/v1/water-bodies/${id}/watch-email`, {
      method: "POST",
      json: threshold ? { email, threshold } : { email },
    }),
  unwatchWaterBody: (id: UUID, endpoint: string) =>
    request<void>(`/api/v1/water-bodies/${id}/unwatch`, { method: "POST", json: { endpoint } }),
  stacItemUrl: (id: UUID) => `${env.NEXT_PUBLIC_API_URL}/api/v1/stac/items/${id}`,
  stacCatalogUrl: () => `${env.NEXT_PUBLIC_API_URL}/api/v1/stac`,
  assessmentsCsvUrl: (waterBodyId: UUID) =>
    `${env.NEXT_PUBLIC_API_URL}/api/v1/exports/assessments.csv?water_body_id=${waterBodyId}`,
  assessmentsGeojsonUrl: (waterBodyId: UUID) =>
    `${env.NEXT_PUBLIC_API_URL}/api/v1/exports/assessments.geojson?water_body_id=${waterBodyId}`,
  gemsCsvUrl: (waterBodyId: UUID) =>
    `${env.NEXT_PUBLIC_API_URL}/api/v1/exports/gems.csv?water_body_id=${waterBodyId}`,
};

/**
 * An assessment that saw too little clear water has no risk level: clear level and score so every
 * list, chart and ranking treats it as unscored. Its `confidence` says why.
 */
export function withoutUnscoredLevel(item: MonitoringSessionListItem): MonitoringSessionListItem {
  return item.confidence === "insufficient"
    ? { ...item, risk_level: null, risk_score: null }
    : item;
}
