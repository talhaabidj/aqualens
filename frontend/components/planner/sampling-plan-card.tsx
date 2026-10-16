"use client";

import { useQuery } from "@tanstack/react-query";
import { FlaskConical } from "lucide-react";
import Link from "next/link";

import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { DrinkingWaterBadge } from "@/components/water-body/drinking-water-badge";
import { api } from "@/lib/api-client";
import type { SamplingPlan } from "@/lib/api-types";
import { queryKeys } from "@/lib/query-keys";
import { cn } from "@/lib/utils";

const LEVEL = {
  low: "text-risk-low",
  medium: "text-risk-medium",
  high: "text-risk-high",
  insufficient: "text-muted-foreground",
} as const;

/** Data-only view, so it can be rendered and tested without a query client. */
export function SamplingPlanView({ plan }: { plan: SamplingPlan }) {
  if (plan.priorities.length === 0) {
    return (
      <p className="text-sm text-muted-foreground">
        Complete an assessment to see where a lab sample would tell you the most.
      </p>
    );
  }
  return (
    <>
      <ol className="space-y-2">
        {plan.priorities.map((p, i) => (
          <li
            key={p.water_body_id}
            className="grid grid-cols-[1.5rem_minmax(0,1fr)] gap-x-2 rounded-md border border-border bg-surface-1 px-3 py-2.5 sm:grid-cols-[1.5rem_minmax(0,1fr)_auto]"
          >
            <span className="pt-0.5 font-mono text-xs text-muted-foreground">{i + 1}</span>
            <div className="min-w-0">
              <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
                <Link
                  href={`/sessions/${p.session_id}`}
                  className="text-sm font-medium hover:underline"
                >
                  {p.water_body}
                </Link>
                {p.drinking_water_source ? <DrinkingWaterBadge /> : null}
              </div>
              <p className="mt-1 text-xs text-muted-foreground">
                <span
                  className={cn(
                    "font-medium",
                    p.level !== "insufficient" && "capitalize",
                    LEVEL[p.level],
                  )}
                >
                  {p.level === "insufficient" ? "No clear view" : p.level}
                </span>{" "}
                · {p.reason}
              </p>
            </div>
            <p className="col-start-2 mt-2 font-mono text-xs tabular-nums sm:col-start-3 sm:mt-0 sm:text-right">
              <span className="text-base text-foreground">
                {Math.round(p.p_other_band * 100)} %
              </span>
              <span className="block text-2xs tracking-wider text-muted-foreground uppercase">
                chance of another band
              </span>
            </p>
          </li>
        ))}
      </ol>
      <p className="mt-3 text-2xs text-muted-foreground">
        Ranked by the chance that a lab sample would put the water body in a different risk band
        than the satellite did. Uncertainty: the spread of the last {plan.assumptions.history}{" "}
        scores, or {plan.assumptions.sigma_default_points} points with fewer than three, plus{" "}
        {plan.assumptions.drift_points_per_day} points per day since the last satellite look; both
        values are measured against NOAA lab samples for the chlorophyll part of the score (see
        Verified). Drinking-water sources carry weight {plan.assumptions.drinking_water_weight}.{" "}
        {plan.water_bodies_considered} water bodies considered.
      </p>
    </>
  );
}

/** Where to sample first: the water bodies where a lab sample is most likely to change the answer. */
export function SamplingPlanCard() {
  const plan = useQuery({
    queryKey: queryKeys.samplingPlan,
    queryFn: () => api.getSamplingPlan(5),
  });
  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2">
          <FlaskConical className="size-4 text-aqua-500" aria-hidden />
          Where to sample first
        </CardTitle>
      </CardHeader>
      <CardContent>
        {plan.isPending ? (
          <Skeleton className="h-32 w-full rounded-md" />
        ) : plan.data ? (
          <SamplingPlanView plan={plan.data} />
        ) : (
          <p className="text-sm text-muted-foreground">The planner is unavailable right now.</p>
        )}
      </CardContent>
    </Card>
  );
}
