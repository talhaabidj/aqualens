"use client";

import Link from "next/link";

import { ArtSatelliteReads } from "@/components/art/illustrations";
import { ScenePicture } from "@/components/session/scene-picture";
import { useSessions } from "@/hooks/use-sessions";
import type { MonitoringSessionListItem, RiskLevel } from "@/lib/api-types";
import { formatRelative } from "@/lib/format";
import { waterBodyTitle } from "@/lib/location";
import { cn } from "@/lib/utils";

const LEVEL: Record<RiskLevel, { label: string; chip: string }> = {
  low: { label: "Low", chip: "bg-risk-low text-risk-low-fg" },
  medium: { label: "Medium", chip: "bg-risk-medium text-risk-medium-fg" },
  high: { label: "High", chip: "bg-[oklch(0.55_0.2_30)] text-white" },
};

/** The newest scored look of each water body that has a satellite picture, newest first. */
export function latestLooks(sessions: MonitoringSessionListItem[], count: number) {
  const seen = new Set<string>();
  const out: MonitoringSessionListItem[] = [];
  for (const s of sessions) {
    if (s.status !== "complete" || !s.scene_image || !s.risk_level) continue;
    if (s.confidence === "insufficient" || seen.has(s.water_body_id)) continue;
    seen.add(s.water_body_id);
    out.push(s);
  }
  // Named lakes first, newest first within each group.
  const named = /[A-Za-z\u00C0-\u024F]{3}/;
  const score = (s: MonitoringSessionListItem) =>
    named.test(s.water_body_name.replace(/[NSEW]\b/g, "")) ? 0 : 1;
  return out.sort((a, b) => score(a) - score(b)).slice(0, count);
}

/**
 * The hero's picture: lakes this service has assessed, as the satellite saw them, with their
 * levels. Real data, live; an illustration when the service has nothing to show yet.
 */
export function LiveLakes() {
  const sessions = useSessions({ limit: 40 });
  const looks = latestLooks(sessions.data ?? [], 4);

  if (sessions.isPending) {
    return (
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4" aria-hidden>
        {[0, 1, 2, 3].map((i) => (
          <div key={i} className="aspect-[3/2] animate-shimmer rounded-xl shimmer" />
        ))}
      </div>
    );
  }
  if (looks.length === 0) {
    return <ArtSatelliteReads className="mx-auto w-72" />;
  }
  return (
    <figure>
      <ul className="grid grid-cols-2 gap-3 md:grid-cols-4">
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
                  {s.scene_capture_date ? (
                    <p className="text-xs text-muted-foreground">
                      Seen {formatRelative(s.scene_capture_date)}
                    </p>
                  ) : null}
                </div>
              </Link>
            </li>
          );
        })}
      </ul>
      <figcaption className="mt-3 flex items-center justify-center gap-2 text-xs text-muted-foreground">
        <span className="size-1.5 animate-pulse rounded-full bg-risk-low" aria-hidden />
        Live from this service: the latest Sentinel-2 image of each lake it watches
      </figcaption>
    </figure>
  );
}
