"use client";

import { useQuery } from "@tanstack/react-query";

import { SectionCard } from "@/components/app/section-card";
import { GlyphCalendar } from "@/components/art/glyphs";
import { Skeleton } from "@/components/ui/skeleton";
import { api } from "@/lib/api-client";
import type { RiskLevel, SatelliteTrend, UUID } from "@/lib/api-types";
import { queryKeys } from "@/lib/query-keys";
import { cn } from "@/lib/utils";

const BAR: Record<RiskLevel, string> = {
  low: "bg-risk-low",
  medium: "bg-risk-medium",
  high: "bg-risk-high",
};

const MONTH = new Intl.DateTimeFormat("en", { month: "short", timeZone: "UTC" });
const MONTH_YEAR = new Intl.DateTimeFormat("en", {
  month: "long",
  year: "numeric",
  timeZone: "UTC",
});

/** Plain-language summary of a trend, from the months the satellite saw. */
export function trendSentence(summary: SatelliteTrend["summary"]): string {
  if (!summary.months_seen) return "No clear satellite view of this water in these months.";
  const above = Math.round((summary.persistence ?? 0) * summary.months_seen);
  const parts = [
    // The WHO's first alert level is where Medium starts, so this counts Medium-or-higher algae
    // months: said so, because "above the alert level" beside a Medium lake read as a contradiction.
    `In ${above} of the ${summary.months_seen} months seen, the satellite read algae at the WHO's first alert level or above, where Medium starts.`,
  ];
  if (summary.peak_month)
    parts.push(`Highest in ${MONTH_YEAR.format(new Date(summary.peak_month))}.`);
  if (summary.direction)
    parts.push(
      summary.direction === "stable"
        ? "No clear change from one year to the next."
        : `${summary.direction === "rising" ? "Rising" : "Falling"} by about ${Math.abs(summary.slope_per_year ?? 0)} points a year, month for month.`,
    );
  return parts.join(" ");
}

/**
 * One clear satellite look per month, scored with the same science as an assessment
 * (GET /water-bodies/{id}/trend). Months with no clear view are shown as gaps, never filled.
 */
export function SatelliteTrendCard({ waterBodyId }: { waterBodyId: UUID }) {
  const trend = useQuery({
    queryKey: queryKeys.trend(waterBodyId, 12),
    queryFn: () => api.getTrend(waterBodyId, 12),
    staleTime: 60 * 60 * 1000,
  });
  return (
    <SectionCard
      glyph={GlyphCalendar}
      title="12 months from space"
      lead="The clearest Sentinel-2 view of each month, scored like an assessment."
    >
      {trend.isPending ? (
        <div className="space-y-2" role="status" aria-busy="true">
          <div className="flex h-40 items-end gap-1.5" aria-hidden>
            {[38, 52, 30, 64, 45, 58, 72, 40, 55, 34, 61, 48].map((h, i) => (
              <Skeleton
                key={i}
                className="flex-1 rounded-t-sm rounded-b-none"
                style={{ height: `${h}%` }}
              />
            ))}
          </div>
          <p className="text-xs text-muted-foreground">
            Reading a year of satellite imagery; the first time takes one to two minutes.
          </p>
        </div>
      ) : trend.isError || !trend.data ? (
        <p className="text-sm text-muted-foreground">
          The monthly views could not be read just now.
        </p>
      ) : (
        <TrendBars trend={trend.data} />
      )}
    </SectionCard>
  );
}

/** What the bar colours mean, tied to the WHO levels the score is built on. */
function LevelKey() {
  return (
    <ul className="mt-3 flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted-foreground">
      <li className="flex items-center gap-1.5">
        <span className={cn("size-2 rounded-full", BAR.low)} aria-hidden /> Low: no sign of WHO
        alert level 1
      </li>
      <li className="flex items-center gap-1.5">
        <span className={cn("size-2 rounded-full", BAR.medium)} aria-hidden /> Medium: reads like
        WHO alert level 1
      </li>
      <li className="flex items-center gap-1.5">
        <span className={cn("size-2 rounded-full", BAR.high)} aria-hidden /> High: reads like WHO
        alert level 2
      </li>
    </ul>
  );
}

export function TrendBars({ trend }: { trend: SatelliteTrend }) {
  return (
    <div>
      <ol className="flex h-40 items-end gap-1.5" aria-label="Score per month">
        {trend.months.map(({ month, look }) => (
          <li
            key={month}
            className="flex h-full min-w-0 flex-1 flex-col items-center justify-end gap-1"
          >
            {look ? (
              <div
                className={cn("w-full rounded-t-sm", BAR[look.level])}
                style={{ height: `${Math.max(3, look.score)}%` }}
                title={`${MONTH_YEAR.format(new Date(month))}: ${look.score} (${look.level})${look.chla_ug_l !== null ? `, ~${Math.round(look.chla_ug_l)} µg/L chlorophyll-a` : ""}`}
              >
                <span className="sr-only">
                  {MONTH_YEAR.format(new Date(month))}: score {look.score}, {look.level}
                </span>
              </div>
            ) : (
              <div className="h-full w-full rounded-sm border border-dashed border-border">
                <span className="sr-only">{MONTH_YEAR.format(new Date(month))}: no clear view</span>
              </div>
            )}
            <span className="text-2xs text-muted-foreground" aria-hidden>
              {MONTH.format(new Date(month)).slice(0, 1)}
            </span>
          </li>
        ))}
      </ol>
      <LevelKey />
      <p className="mt-3 text-sm">{trendSentence(trend.summary)}</p>
      {trend.summary.direction_note && trend.summary.months_seen ? (
        <p className="mt-1 text-xs text-muted-foreground">{trend.summary.direction_note}</p>
      ) : null}
    </div>
  );
}
