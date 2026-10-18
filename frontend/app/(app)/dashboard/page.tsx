"use client";

import Link from "next/link";
import { ArrowRight, ChevronRight } from "lucide-react";

import { SamplingPlanCard } from "@/components/planner/sampling-plan-card";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { FadeIn } from "@/components/motion/fade-in";
import { DrinkingWaterBadge } from "@/components/water-body/drinking-water-badge";
import { NearMe } from "@/components/water-body/near-me";
import { useSessions } from "@/hooks/use-sessions";
import { useWaterBodies } from "@/hooks/use-water-bodies";
import type { MonitoringSessionListItem, RiskLevel, WaterBody } from "@/lib/api-types";
import { formatDate, formatRelative } from "@/lib/format";
import { cn } from "@/lib/utils";

const LEVEL_TEXT: Record<RiskLevel, string> = {
  low: "text-risk-low",
  medium: "text-risk-medium",
  high: "text-risk-high",
};
const LEVEL_DOT: Record<RiskLevel, string> = {
  low: "bg-risk-low",
  medium: "bg-risk-medium",
  high: "bg-risk-high",
};

type Row = { body: WaterBody; latest: MonitoringSessionListItem | null };

/** Each water body with its newest completed assessment; the riskiest and drinking-water first. */
function latestPerWaterBody(bodies: WaterBody[], sessions: MonitoringSessionListItem[]): Row[] {
  const latest = new Map<string, MonitoringSessionListItem>();
  for (const s of sessions) {
    if (s.status === "complete" && !latest.has(s.water_body_id)) latest.set(s.water_body_id, s);
  }
  const rank = { high: 0, medium: 1, low: 2 } as const;
  return bodies
    .map((body) => ({ body, latest: latest.get(body.id) ?? null }))
    .sort((a, b) => {
      const ra = a.latest?.risk_level ? rank[a.latest.risk_level] : 3;
      const rb = b.latest?.risk_level ? rank[b.latest.risk_level] : 3;
      if (ra !== rb) return ra - rb;
      if (a.body.drinking_water_source !== b.body.drinking_water_source)
        return a.body.drinking_water_source ? -1 : 1;
      return a.body.name.localeCompare(b.body.name);
    });
}

export default function DashboardPage() {
  const sessions = useSessions({ limit: 100 });
  const waterBodies = useWaterBodies();
  const loading = sessions.isLoading || waterBodies.isLoading;
  const rows = latestPerWaterBody(waterBodies.data ?? [], sessions.data ?? []);
  const attention = rows.filter(
    (r) => r.latest?.risk_level === "medium" || r.latest?.risk_level === "high",
  ).length;
  const drinking = rows.filter((r) => r.body.drinking_water_source).length;
  const newestLook = (sessions.data ?? [])
    .map((s) => s.scene_capture_date)
    .filter((d): d is string => Boolean(d))
    .sort()
    .at(-1);

  return (
    <div className="container max-w-7xl py-8 sm:py-10">
      <FadeIn>
        <header className="flex flex-wrap items-end justify-between gap-4">
          <div>
            <p className="font-mono text-2xs tracking-wider text-muted-foreground uppercase">
              Overview
            </p>
            <h1 className="mt-1 font-display text-3xl tracking-tight sm:text-4xl">Dashboard</h1>
            <p className="mt-2 max-w-xl text-muted-foreground">
              What needs attention across the water you monitor, and where a lab sample would tell
              you the most.
            </p>
          </div>
          <Button asChild>
            <Link href="/monitor">
              Assess a water body
              <ArrowRight className="size-4" />
            </Link>
          </Button>
        </header>
      </FadeIn>

      <section aria-label="Summary" className="mt-6 grid grid-cols-3 gap-2 sm:mt-8 sm:gap-3">
        <Stat
          label="Water bodies"
          value={loading ? null : String(rows.length)}
          note={drinking ? `${drinking} drinking-water` : "monitored"}
        />
        <Stat
          label="Need attention"
          value={loading ? null : String(attention)}
          note="medium or high now"
          tone={attention > 0 ? "text-risk-medium" : undefined}
        />
        <Stat
          label="Newest look"
          value={loading ? null : newestLook ? formatDate(newestLook) : "—"}
          note={newestLook ? formatRelative(newestLook) : "no scenes yet"}
          small
        />
      </section>

      <section className="mt-6 grid grid-cols-1 gap-6 lg:grid-cols-[2fr_1fr]">
        <FadeIn>
          <SamplingPlanCard />
        </FadeIn>
        <FadeIn delay={0.05}>
          <NearMe rows={rows} />
        </FadeIn>
      </section>

      <section className="mt-6 grid grid-cols-1 gap-6 lg:grid-cols-[2fr_1fr]">
        <FadeIn>
          <Card>
            <CardHeader className="flex flex-row items-center justify-between">
              <CardTitle>Water bodies</CardTitle>
              <Link
                href="/water-bodies"
                className="font-mono text-2xs tracking-wider text-muted-foreground uppercase hover:text-foreground"
              >
                Manage
              </Link>
            </CardHeader>
            <CardContent>
              {loading ? (
                <Skeleton className="h-40 w-full rounded-md" />
              ) : rows.length === 0 ? (
                <EmptyState />
              ) : (
                <ul className="divide-y divide-border">
                  {rows.map(({ body, latest }) => (
                    <li key={body.id}>
                      <Link
                        href={`/water-bodies/${body.id}`}
                        className="group grid grid-cols-[minmax(0,1fr)_auto] items-center gap-3 py-3"
                      >
                        <div className="min-w-0">
                          <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
                            <span className="font-medium group-hover:underline">{body.name}</span>
                            {body.drinking_water_source ? <DrinkingWaterBadge /> : null}
                          </div>
                          <p className="mt-0.5 text-xs text-muted-foreground">
                            {latest?.scene_capture_date
                              ? `Satellite look ${formatRelative(latest.scene_capture_date)}`
                              : "Not assessed yet"}
                          </p>
                        </div>
                        <div className="flex items-center gap-3">
                          {latest?.risk_level && latest.risk_score !== null ? (
                            <span className="text-right">
                              <span
                                className={cn(
                                  "inline-flex items-center gap-1.5 text-xs font-medium capitalize",
                                  LEVEL_TEXT[latest.risk_level],
                                )}
                              >
                                <span
                                  className={cn(
                                    "size-1.5 rounded-full",
                                    LEVEL_DOT[latest.risk_level],
                                  )}
                                  aria-hidden
                                />
                                {latest.risk_level}
                              </span>
                              <span className="block font-mono text-sm tabular-nums">
                                {Math.round(latest.risk_score * 100)}
                                <span className="text-muted-foreground"> / 100</span>
                              </span>
                            </span>
                          ) : latest?.confidence === "insufficient" ? (
                            <span className="font-mono text-2xs tracking-wider text-muted-foreground uppercase">
                              No clear view
                            </span>
                          ) : null}
                          <ChevronRight
                            className="size-4 text-muted-foreground transition-transform group-hover:translate-x-0.5"
                            aria-hidden
                          />
                        </div>
                      </Link>
                    </li>
                  ))}
                </ul>
              )}
            </CardContent>
          </Card>
        </FadeIn>
        <FadeIn delay={0.05}>
          <Card>
            <CardHeader className="flex flex-row items-center justify-between">
              <CardTitle>Recent assessments</CardTitle>
              <Link
                href="/sessions"
                className="font-mono text-2xs tracking-wider text-muted-foreground uppercase hover:text-foreground"
              >
                View all
              </Link>
            </CardHeader>
            <CardContent>
              {sessions.isLoading ? (
                <Skeleton className="h-40 w-full rounded-md" />
              ) : sessions.data && sessions.data.length > 0 ? (
                <ul className="divide-y divide-border">
                  {sessions.data.slice(0, 6).map((s) => (
                    <li key={s.id}>
                      <Link
                        href={`/sessions/${s.id}`}
                        className="group grid grid-cols-[minmax(0,1fr)_auto] items-center gap-3 py-2.5"
                      >
                        <span className="min-w-0">
                          <span className="block truncate text-sm group-hover:underline">
                            {s.water_body_name}
                          </span>
                          <span className="block text-xs text-muted-foreground">
                            {s.scene_capture_date
                              ? `Scene of ${formatDate(s.scene_capture_date)}`
                              : s.status === "failed"
                                ? "Failed"
                                : "In progress"}
                          </span>
                        </span>
                        {s.risk_level && s.risk_score !== null ? (
                          <span
                            className={cn(
                              "font-mono text-sm tabular-nums",
                              LEVEL_TEXT[s.risk_level],
                            )}
                          >
                            {Math.round(s.risk_score * 100)}
                          </span>
                        ) : (
                          <span className="font-mono text-2xs text-muted-foreground uppercase">
                            {s.confidence === "insufficient" ? "no clear view" : s.status}
                          </span>
                        )}
                      </Link>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="text-sm text-muted-foreground">No assessments yet.</p>
              )}
            </CardContent>
          </Card>
        </FadeIn>
      </section>
    </div>
  );
}

function Stat({
  label,
  value,
  note,
  tone,
  small,
}: {
  label: string;
  value: string | null;
  note: string;
  tone?: string;
  small?: boolean;
}) {
  return (
    <Card>
      <CardContent className="space-y-1 p-3 sm:p-5">
        <p className="font-mono text-[0.625rem] leading-tight tracking-wider text-muted-foreground uppercase sm:text-2xs">
          {label}
        </p>
        {value === null ? (
          <Skeleton className="h-8 w-12" />
        ) : (
          <p
            className={cn(
              "font-display tracking-tight",
              small ? "text-base sm:text-2xl" : "text-2xl sm:text-3xl",
              tone,
            )}
          >
            {value}
          </p>
        )}
        <p className="text-2xs text-muted-foreground sm:text-xs">{note}</p>
      </CardContent>
    </Card>
  );
}

function EmptyState() {
  return (
    <div className="rounded-md border border-dashed border-border bg-surface-1 p-8 text-center">
      <p className="font-display text-lg tracking-tight">Assess your first water body</p>
      <p className="mx-auto mt-1 max-w-sm text-sm text-muted-foreground">
        Search a reservoir or lake, paste coordinates, or tap the map. An assessment takes about a
        minute on a clear scene.
      </p>
      <Button asChild className="mt-4">
        <Link href="/monitor">Open monitor</Link>
      </Button>
    </div>
  );
}
