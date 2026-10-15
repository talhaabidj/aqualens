"use client";

import { useQuery } from "@tanstack/react-query";
import { Satellite } from "lucide-react";

import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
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
    `Chlorophyll was at or above the WHO alert level (12 µg/L) in ${above} of the ${summary.months_seen} months seen.`,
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
    <Card>
      <CardHeader>
        <CardTitle className="inline-flex items-center gap-2">
          <Satellite className="size-4 text-aqua-500" aria-hidden />
          12 months from space
        </CardTitle>
        <p className="text-sm text-muted-foreground">
          The clearest Sentinel-2 view of each month, scored like an assessment.
        </p>
      </CardHeader>
      <CardContent>
        {trend.isPending ? (
          <div className="space-y-2">
            <div className="h-40 animate-pulse rounded-md bg-surface-1" />
            <p className="text-xs text-muted-foreground">
              Reading a year of satellite imagery; the first time takes about a minute.
            </p>
          </div>
        ) : trend.isError || !trend.data ? (
          <p className="text-sm text-muted-foreground">
            The monthly views could not be read just now.
          </p>
        ) : (
          <TrendBars trend={trend.data} />
        )}
      </CardContent>
    </Card>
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
      <p className="mt-3 text-sm">{trendSentence(trend.summary)}</p>
      {trend.summary.direction_note && trend.summary.months_seen ? (
        <p className="mt-1 text-xs text-muted-foreground">{trend.summary.direction_note}</p>
      ) : null}
    </div>
  );
}
