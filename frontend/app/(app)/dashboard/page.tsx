"use client";

import Link from "next/link";
import type { ComponentType } from "react";
import { ArrowRight, Plus } from "lucide-react";

import { LoadProblem } from "@/components/app/load-problem";
import { PageHeader } from "@/components/app/page-header";
import { SectionCard } from "@/components/app/section-card";
import { InboxCard } from "@/components/dashboard/inbox-card";
import {
  GlyphAlert,
  GlyphHistory,
  GlyphLakes,
  GlyphSatelliteImage,
  GlyphWaterMap,
} from "@/components/art/glyphs";
import { AnimatedNumber } from "@/components/motion/animated-number";
import { FadeIn } from "@/components/motion/fade-in";
import { Stagger, StaggerItem } from "@/components/motion/stagger";
import { GettingStarted, WelcomeTour } from "@/components/onboarding/getting-started";
import { SamplingPlanCard } from "@/components/planner/sampling-plan-card";
import { Button } from "@/components/ui/button";

import { Skeleton } from "@/components/ui/skeleton";
import { NearMe } from "@/components/water-body/near-me";
import { WaterCard } from "@/components/water-body/water-card";
import { useLatestSessions, useSessions } from "@/hooks/use-sessions";
import { useWaterBodies } from "@/hooks/use-water-bodies";
import type { MonitoringSessionListItem, RiskLevel, WaterBody } from "@/lib/api-types";
import { formatDate, formatRelative } from "@/lib/format";
import { waterBodyTitle } from "@/lib/location";
import { cn } from "@/lib/utils";
import { TermInfo } from "@/components/ui/term-info";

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
  // Each water body's newest completed look (all of them), and the five newest runs of any kind.
  const sessions = useLatestSessions();
  const recent = useSessions({ limit: 5 });
  const waterBodies = useWaterBodies();
  const loading = sessions.isLoading || waterBodies.isLoading;
  // A failed load is not an empty account: say so instead of "Getting started".
  const failed = (sessions.error && !sessions.data) || (waterBodies.error && !waterBodies.data);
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
  const empty = !loading && !failed && rows.length === 0;

  return (
    <div className="container space-y-10 max-w-7xl py-8 sm:py-10">
      <FadeIn>
        <PageHeader
          glyph={GlyphWaterMap}
          title="Overview"
          lead="The water bodies on this service, what needs attention, and where to sample first."
          actions={
            <>
              <WelcomeTour />
              <Button asChild>
                <Link href="/monitor">
                  <Plus className="size-4" aria-hidden />
                  New assessment
                </Link>
              </Button>
            </>
          }
        />
      </FadeIn>

      {failed ? (
        <LoadProblem
          error={sessions.error ?? waterBodies.error}
          what="overview"
          onRetry={() => {
            sessions.refetch();
            waterBodies.refetch();
          }}
        />
      ) : null}

      {empty ? <GettingStarted /> : null}

      {!empty && !failed ? (
        <section aria-label="Summary" className="grid grid-cols-1 gap-3 min-[480px]:grid-cols-3">
          <Stat
            glyph={GlyphLakes}
            label="Water bodies"
            value={loading ? null : rows.length}
            note={drinking ? `${drinking} supply drinking water` : "monitored"}
          />
          <Stat
            glyph={GlyphAlert}
            label="Need attention"
            value={loading ? null : attention}
            note="medium or high now"
            tone={attention > 0 ? "text-risk-medium-fg dark:text-risk-medium" : undefined}
          />
          <Stat
            glyph={GlyphSatelliteImage}
            label="Newest image"
            value={loading ? null : newestLook ? formatRelative(newestLook) : "—"}
            note={newestLook ? formatDate(newestLook) : "no images yet"}
            text
          />
        </section>
      ) : null}

      {!empty && !failed ? (
        <section aria-labelledby="water-heading" className="space-y-4">
          <div className="flex items-end justify-between gap-3">
            <div>
              <h2 id="water-heading" className="text-xl font-semibold tracking-tight">
                Water bodies
              </h2>
              <p className="inline-flex items-center gap-1.5 text-sm text-muted-foreground">
                Highest risk first, drinking-water sources before others. What the levels mean
                <TermInfo termKey="riskLevels" />
              </p>
            </div>
            <Link
              href="/water-bodies"
              className="inline-flex items-center gap-1 text-sm font-medium text-primary underline-offset-4 hover:underline"
            >
              All water bodies <ArrowRight className="size-4" aria-hidden />
            </Link>
          </div>
          {loading ? (
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-3">
              {[0, 1, 2].map((i) => (
                <Skeleton key={i} className="aspect-[4/3] rounded-xl" />
              ))}
            </div>
          ) : (
            <Stagger className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-3">
              {rows.slice(0, 6).map(({ body, latest }, i) => (
                <StaggerItem key={body.id}>
                  <WaterCard body={body} latest={latest} priority={i < 3} />
                </StaggerItem>
              ))}
            </Stagger>
          )}
        </section>
      ) : null}

      {!empty && !failed ? (
        <section className="grid grid-cols-1 gap-6 lg:grid-cols-[3fr_2fr]">
          <FadeIn>
            <SamplingPlanCard />
          </FadeIn>
          <div className="space-y-6">
            <FadeIn delay={0.05}>
              <InboxCard />
            </FadeIn>
            <FadeIn delay={0.05}>
              <RecentAssessments sessions={recent.data ?? []} loading={recent.isLoading} />
            </FadeIn>
            <FadeIn delay={0.1}>
              <NearMe rows={rows} />
            </FadeIn>
          </div>
        </section>
      ) : null}
    </div>
  );
}

const LEVEL_WORD: Record<RiskLevel, string> = { low: "Low", medium: "Medium", high: "High" };

function RecentAssessments({
  sessions,
  loading,
}: {
  sessions: MonitoringSessionListItem[];
  loading: boolean;
}) {
  return (
    <SectionCard
      glyph={GlyphHistory}
      title="Recent assessments"
      action={
        <Link
          href="/sessions"
          className="text-sm font-medium text-primary underline-offset-4 hover:underline"
        >
          View all
        </Link>
      }
    >
      {loading ? (
        <Skeleton className="h-40 w-full rounded-md" />
      ) : sessions.length ? (
        <ul className="divide-y divide-border">
          {sessions.slice(0, 5).map((s) => (
            <li key={s.id}>
              <Link
                href={`/sessions/${s.id}`}
                prefetch={false}
                className="group flex items-center justify-between gap-3 py-2.5"
              >
                <span className="min-w-0">
                  <span className="block truncate text-sm font-medium group-hover:text-primary">
                    {waterBodyTitle({ name: s.water_body_name })}
                  </span>
                  <span className="block text-xs text-muted-foreground">
                    {s.scene_capture_date
                      ? `Image of ${formatDate(s.scene_capture_date)}`
                      : s.status === "failed"
                        ? "Stopped"
                        : "In progress"}
                  </span>
                </span>
                {s.risk_level && s.risk_score !== null && s.confidence !== "insufficient" ? (
                  <span className="flex shrink-0 items-center gap-1.5 text-sm">
                    <span
                      className={cn("size-2 rounded-full", LEVEL_DOT[s.risk_level])}
                      aria-hidden
                    />
                    {LEVEL_WORD[s.risk_level]}
                    <span className="text-muted-foreground tabular-nums">
                      {Math.round(s.risk_score * 100)}
                    </span>
                  </span>
                ) : (
                  <span className="shrink-0 text-xs text-muted-foreground">
                    {s.confidence === "insufficient"
                      ? "No clear view"
                      : s.status === "failed"
                        ? "Stopped"
                        : "Running"}
                  </span>
                )}
              </Link>
            </li>
          ))}
        </ul>
      ) : (
        <p className="text-sm text-muted-foreground">No assessments yet.</p>
      )}
    </SectionCard>
  );
}

function Stat({
  glyph: Glyph,
  label,
  value,
  note,
  tone,
  text,
}: {
  glyph: ComponentType<{ className?: string }>;
  label: string;
  value: number | string | null;
  note: string;
  tone?: string;
  /** The value is words, not a number. */
  text?: boolean;
}) {
  return (
    <div className="group flex items-start gap-4 rounded-2xl border border-border bg-card p-4 shadow-elev-1 sm:p-5">
      <Glyph className="size-12 max-sm:hidden" />
      <div className="min-w-0">
        <p className="eyebrow">{label}</p>
        {value === null ? (
          <Skeleton className="mt-1 h-9 w-12" />
        ) : typeof value === "number" ? (
          <AnimatedNumber
            value={value}
            className={cn("mt-1 block text-3xl font-semibold tracking-tight tabular-nums", tone)}
          />
        ) : (
          <p
            className={cn(
              "mt-1 font-semibold tracking-tight",
              text ? "text-lg sm:text-2xl" : "text-3xl",
              tone,
            )}
          >
            {value}
          </p>
        )}
        <p className="mt-0.5 text-xs text-muted-foreground">{note}</p>
      </div>
    </div>
  );
}
