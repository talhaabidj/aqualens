"use client";

import { useQueries, useQuery } from "@tanstack/react-query";
import { LocateFixed } from "lucide-react";
import Link from "next/link";

import { ArtSatelliteReads } from "@/components/art/illustrations";
import { ScenePicture } from "@/components/session/scene-picture";
import { WakingNote } from "@/components/ui/waking-note";
import { useBrowserPosition } from "@/hooks/use-browser-position";
import { useSessions } from "@/hooks/use-sessions";
import { api } from "@/lib/api-client";
import type { MonitoringSessionListItem, RiskLevel, WaterBody } from "@/lib/api-types";
import { distanceKm, formatKm } from "@/lib/distance";
import { formatRelative } from "@/lib/format";
import { waterBodyTitle } from "@/lib/location";
import { queryKeys } from "@/lib/query-keys";
import { hasName, showsWell } from "@/lib/showcase";
import { cn } from "@/lib/utils";

const LEVEL: Record<RiskLevel, { label: string; chip: string }> = {
  low: { label: "Low", chip: "bg-risk-low text-risk-low-fg" },
  medium: { label: "Medium", chip: "bg-risk-medium text-risk-medium-fg" },
  high: { label: "High", chip: "bg-risk-high-solid text-white" },
};

/**
 * The newest scored look of each water body that has a satellite picture. Clear, confident looks
 * first (so the hero is not a row of cloud), then named lakes, newest first within each group.
 */
export function latestLooks(sessions: MonitoringSessionListItem[], count: number) {
  const seen = new Set<string>();
  const out: MonitoringSessionListItem[] = [];
  for (const s of sessions) {
    if (s.status !== "complete" || !s.scene_image || !s.risk_level) continue;
    if (s.confidence === "insufficient" || seen.has(s.water_body_id)) continue;
    seen.add(s.water_body_id);
    out.push(s);
  }
  // Array.sort is stable, so the newest stays first within each group.
  const score = (s: MonitoringSessionListItem) =>
    (showsWell(s) ? 0 : 2) + (hasName(s.water_body_name) ? 0 : 1);
  return out.sort((a, b) => score(a) - score(b)).slice(0, count);
}

/** How many of the nearest water bodies are checked for a satellite look. */
const NEAR_CANDIDATES = 8;
/** Beyond this, the nearest look is not "near you": the page offers to assess one instead. */
const FAR_KM = 300;

type Look = MonitoringSessionListItem & { km?: number };

/** The water bodies closest to a point, nearest first (those without a centroid are skipped). */
export function nearestBodies(bodies: WaterBody[], lat: number, lon: number, count: number) {
  return bodies
    .filter((b) => b.centroid)
    .map((b) => {
      const [bLon, bLat] = b.centroid!.coordinates;
      return { body: b, km: distanceKm(lat, lon, bLat, bLon) };
    })
    .sort((a, b) => a.km - b.km)
    .slice(0, count);
}

/** The latest look of each of the nearest water bodies that has one, nearest first. */
export function nearestLooks(
  near: { body: WaterBody; km: number }[],
  sessionsOf: (id: string) => MonitoringSessionListItem[] | undefined,
  count: number,
): Look[] {
  const out: Look[] = [];
  for (const { body, km } of near) {
    const [look] = latestLooks(sessionsOf(body.id) ?? [], 1);
    if (look) out.push({ ...look, km });
    if (out.length === count) break;
  }
  return out;
}

/**
 * The hero's picture: lakes this service has assessed, as the satellite saw them, with their
 * levels. Real data, live; an illustration when the service has nothing to show yet. When the
 * visitor shares a position (asked only on a click, or read at once if this site is already
 * allowed), the lakes nearest to them, with how far each is; the position stays in the browser.
 */
export function LiveLakes() {
  const sessions = useSessions({ limit: 40 });
  const { position, locate } = useBrowserPosition();
  const found = position.kind === "found" ? position : null;

  const bodies = useQuery({
    queryKey: queryKeys.waterBodies,
    queryFn: () => api.listWaterBodies(),
    enabled: Boolean(found),
  });
  const near =
    found && bodies.data ? nearestBodies(bodies.data, found.lat, found.lon, NEAR_CANDIDATES) : [];
  const nearSessions = useQueries({
    queries: near.map(({ body }) => ({
      queryKey: [...queryKeys.sessions({ water_body_id: body.id }), "latest"],
      queryFn: () => api.listSessions({ water_body_id: body.id, limit: 5 }),
    })),
  });
  const nearReady = near.length > 0 && nearSessions.every((q) => !q.isPending);
  const byBody = new Map(near.map(({ body }, i) => [body.id, nearSessions[i]?.data]));
  const nearby = nearReady ? nearestLooks(near, (id) => byBody.get(id), 4) : [];

  const looks: Look[] = nearby.length > 0 ? nearby : latestLooks(sessions.data ?? [], 4);
  const showingNear = nearby.length > 0;
  const far = showingNear && (nearby[0]?.km ?? 0) > FAR_KM;

  if (sessions.isPending && !showingNear) {
    return (
      <div>
        <div className="grid grid-cols-2 gap-3 md:grid-cols-4" aria-hidden>
          {[0, 1, 2, 3].map((i) => (
            <div key={i} className="aspect-[3/2] animate-shimmer rounded-xl shimmer" />
          ))}
        </div>
        <WakingNote className="mt-3" />
      </div>
    );
  }
  if (looks.length === 0) {
    return <ArtSatelliteReads className="mx-auto w-72" />;
  }
  return (
    <figure>
      <ul className="grid grid-cols-2 gap-3 md:grid-cols-4" aria-live="polite">
        {looks.map((s, i) => {
          const level = LEVEL[s.risk_level!];
          return (
            <li key={s.id}>
              <Link
                href={`/sessions/${s.id}`}
                className="group block lift overflow-hidden rounded-xl border border-border bg-card text-left"
              >
                <div className="relative">
                  <ScenePicture
                    image={s.scene_image}
                    alt={`Sentinel-2 image of ${s.water_body_name}`}
                    level={s.risk_level}
                    showOutline={false}
                    caption={false}
                    priority={i < 2}
                    renderWidth={480} // a quarter of the hero row: about 250 px wide
                    className="rounded-none"
                  />
                  <span
                    className={cn(
                      "absolute top-2 left-2 rounded-full px-2 py-0.5 text-xs font-semibold shadow-elev-2",
                      level.chip,
                    )}
                  >
                    {level.label}
                  </span>
                </div>
                <div className="px-3 py-2">
                  <p className="truncate text-sm font-medium group-hover:text-primary">
                    {waterBodyTitle({ name: s.water_body_name })}
                  </p>
                  <p className="text-xs text-muted-foreground">
                    {s.km !== undefined ? `${formatKm(s.km)} away` : null}
                    {s.km !== undefined && s.scene_capture_date ? " · " : null}
                    {s.scene_capture_date
                      ? `${s.km !== undefined ? "seen" : "Seen"} ${formatRelative(s.scene_capture_date)}`
                      : null}
                  </p>
                </div>
              </Link>
            </li>
          );
        })}
      </ul>
      <figcaption className="mt-3 flex flex-wrap items-center justify-center gap-x-2 gap-y-1 text-xs text-muted-foreground">
        <span className="size-1.5 animate-pulse rounded-full bg-risk-low" aria-hidden />
        {showingNear ? (
          <span>
            Nearest to you: the latest Sentinel-2 image of each lake this service watches. Your
            position stays in this browser.
            {far ? (
              <>
                {" "}
                None is close to you yet:{" "}
                <Link href="/monitor" className="text-primary underline underline-offset-4">
                  check a lake near you
                </Link>
                .
              </>
            ) : null}
          </span>
        ) : (
          <span>
            Live from this service: the newest satellite photo of each lake it watches. Low, Medium
            and High follow the WHO&apos;s algae alert levels.
          </span>
        )}
        {position.kind === "unavailable" ? <span>· your location could not be read</span> : null}
        {position.kind === "unknown" ||
        position.kind === "locating" ||
        position.kind === "unavailable" ? (
          <button
            type="button"
            onClick={locate}
            disabled={position.kind === "locating"}
            className="inline-flex items-center gap-1 rounded-full border border-border px-2 py-0.5 font-medium text-foreground hover:bg-muted focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-hidden disabled:opacity-70"
          >
            <LocateFixed className="size-3" aria-hidden />
            {position.kind === "locating"
              ? "Locating…"
              : position.kind === "unavailable"
                ? "Try again"
                : "Show water near me"}
          </button>
        ) : position.kind === "denied" ? (
          <span>· location not shared, so these are the newest</span>
        ) : null}
      </figcaption>
    </figure>
  );
}
