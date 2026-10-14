"use client";

import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { ArrowRight } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { looksFrom, RiskHistoryChart } from "@/components/water-body/risk-history-chart";
import { useSessions } from "@/hooks/use-sessions";
import { api } from "@/lib/api-client";
import type { MonitoringSessionListItem, RiskLevel } from "@/lib/api-types";
import { formatDate } from "@/lib/format";
import { queryKeys } from "@/lib/query-keys";
import { cn } from "@/lib/utils";

const LEVEL_TEXT: Record<RiskLevel, string> = {
  low: "text-risk-low",
  medium: "text-risk-medium",
  high: "text-risk-high",
};
const SHOWN = ["NDCI", "NDTI", "MNDWI", "NDWI"] as const;

/**
 * The water body with the most satellite looks, the newest first on ties: the richest real
 * example this deployment has. Sessions arrive newest first.
 */
export function pickShowcase(sessions: MonitoringSessionListItem[]) {
  const byBody = new Map<string, MonitoringSessionListItem[]>();
  for (const s of sessions) {
    if (s.status !== "complete" || s.risk_score === null) continue;
    byBody.set(s.water_body_id, [...(byBody.get(s.water_body_id) ?? []), s]);
  }
  let best: MonitoringSessionListItem[] | null = null;
  for (const group of byBody.values()) {
    if (!best || looksFrom(group).length > looksFrom(best).length) best = group;
  }
  return best ? { latest: best[0]!, looks: looksFrom(best) } : null;
}

/** The hero's showcase: a real assessment from this service, never a mock-up. */
export function LiveAssessment() {
  const sessions = useSessions({ limit: 100 });
  const showcase = sessions.data ? pickShowcase(sessions.data) : null;
  const detail = useQuery({
    queryKey: queryKeys.session(showcase?.latest.id ?? "none"),
    queryFn: () => api.getSession(showcase!.latest.id),
    enabled: Boolean(showcase),
  });

  if (sessions.isPending || (showcase && detail.isPending)) {
    return <Skeleton className="h-[26rem] w-full rounded-xl" />;
  }
  if (!showcase || !detail.data?.risk) {
    return (
      <div className="rounded-xl border border-dashed border-border bg-card p-10 text-center">
        <p className="font-display text-xl tracking-tight">No assessments on this service yet</p>
        <p className="mx-auto mt-2 max-w-md text-sm text-muted-foreground">
          The first one takes about a minute: tap a lake or reservoir on the map.
        </p>
        <Button asChild className="mt-5">
          <Link href="/monitor">Assess a water body</Link>
        </Button>
      </div>
    );
  }

  const s = detail.data;
  const risk = s.risk!;
  const score = Math.round(risk.score * 100);
  const coords =
    showcase.latest.water_body_latitude !== null && showcase.latest.water_body_longitude !== null
      ? `${showcase.latest.water_body_latitude.toFixed(3)}°, ${showcase.latest.water_body_longitude.toFixed(3)}°`
      : null;
  return (
    <div className="relative overflow-hidden rounded-xl border border-border bg-card text-left shadow-elev-4">
      <div className="flex items-center gap-2 border-b border-border bg-surface-2 px-4 py-2">
        <span className="inline-flex shrink-0 items-center gap-1.5 rounded-full bg-risk-low/15 px-2 py-0.5 font-mono text-2xs uppercase tracking-wider text-risk-low">
          <span className="size-1.5 animate-pulse rounded-full bg-risk-low" aria-hidden />
          Live
        </span>
        <span className="min-w-0 truncate font-mono text-2xs uppercase tracking-wider text-muted-foreground">
          {s.water_body.name}
          {coords ? ` · ${coords}` : ""}
        </span>
      </div>
      <div className="grid grid-cols-1 gap-px bg-border md:grid-cols-[1.45fr_1fr]">
        <div className="min-w-0 bg-surface-1 p-4 sm:p-6">
          <p className="mb-2 font-mono text-2xs uppercase tracking-wider text-muted-foreground">
            Risk per satellite look
          </p>
          <RiskHistoryChart looks={showcase.looks} />
        </div>
        <div className="min-w-0 space-y-4 bg-surface-0 p-4 sm:p-6">
          <div>
            <p className="text-2xs font-medium uppercase tracking-wider text-muted-foreground">
              Latest look · scene of {formatDate(s.scene_capture_date)}
            </p>
            <p className={cn("font-display text-3xl capitalize", LEVEL_TEXT[risk.level])}>
              {risk.level} · {score}
            </p>
            <p className="text-xs text-muted-foreground">Urgency: {risk.urgency}</p>
          </div>
          <dl className="grid grid-cols-2 gap-2 text-xs">
            {SHOWN.map((name) => {
              const idx = s.indices.find((i) => i.name === name);
              return idx ? (
                <div
                  key={name}
                  className="flex items-center justify-between gap-2 rounded-xs border border-border bg-card px-2.5 py-1.5"
                >
                  <dt className="font-mono text-2xs uppercase tracking-wider text-muted-foreground">
                    {name}
                  </dt>
                  <dd className="font-mono tabular-nums">
                    {idx.value >= 0 ? "+" : "−"}
                    {Math.abs(idx.value).toFixed(3)}
                  </dd>
                </div>
              ) : null;
            })}
          </dl>
          {s.citizen_summary ? (
            <p className="rounded-sm border border-border bg-surface-1 p-3 text-sm">
              {s.citizen_summary.headline}
            </p>
          ) : null}
          <Link
            href={`/sessions/${s.id}`}
            className="group inline-flex items-center gap-1.5 text-sm font-medium text-aqua-600 hover:text-aqua-500 dark:text-aqua-300"
          >
            Open this assessment
            <ArrowRight className="size-4 transition-transform group-hover:translate-x-0.5" />
          </Link>
        </div>
      </div>
    </div>
  );
}
