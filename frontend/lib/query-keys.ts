import type { UUID } from "@/lib/api-types";

export const queryKeys = {
  waterBodies: ["water-bodies"] as const,
  waterBody: (id: UUID) => ["water-bodies", id] as const,
  trend: (id: UUID, months: number) => ["water-bodies", id, "trend", months] as const,
  aiBudget: ["ai-budget"] as const,
  /** Prefix of every assessment list: invalidating it refreshes them all. */
  allSessions: ["sessions"] as const,
  sessions: (filter?: Record<string, unknown>) => ["sessions", filter ?? {}] as const,
  latestSessions: ["sessions", "latest"] as const,
  sessionPages: ["sessions", "pages"] as const,
  session: (id: UUID) => ["sessions", id] as const,
  indices: (id: UUID) => ["sessions", id, "indices"] as const,
  risk: (id: UUID) => ["sessions", id, "risk"] as const,
  evidence: (id: UUID) => ["sessions", id, "evidence"] as const,
  agentTrace: (id: UUID) => ["sessions", id, "agent-trace"] as const,
  drivers: (id: UUID) => ["sessions", id, "drivers"] as const,
  verified: ["verified"] as const,
  live: ["verified", "live"] as const,
  lifecycle: ["verified", "lifecycle"] as const,
  labSamples: (id: string) => ["water-bodies", id, "lab-samples"] as const,
  labMatch: (id: string) => ["water-bodies", id, "lab-match"] as const,
  forecast: (id: string) => ["water-bodies", id, "forecast"] as const,
  ledger: (version: string) => ["verified", "releases", version] as const,
  watchConfig: ["watch", "config"] as const,
  samplingPlan: ["planner"] as const,
  // ~10 m rounding: nearby re-taps share one cached answer (the source data is static).
  waterSnap: (lng: number, lat: number) =>
    ["surface-water", "snap", lng.toFixed(4), lat.toFixed(4)] as const,
};
