"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";

import { SectionCard } from "@/components/app/section-card";
import { GlyphSampleFirst } from "@/components/art/glyphs";
import { Skeleton } from "@/components/ui/skeleton";
import { DrinkingWaterBadge } from "@/components/water-body/drinking-water-badge";
import { api } from "@/lib/api-client";
import type { SamplingPlan } from "@/lib/api-types";
import { queryKeys } from "@/lib/query-keys";
import { cn } from "@/lib/utils";
import { TermInfo } from "@/components/ui/term-info";

const LEVEL = {
  low: {
    label: "Low",
    chip: "border-risk-low/40 bg-risk-low/12 text-risk-low-fg dark:text-risk-low",
  },
  medium: {
    label: "Medium",
    chip: "border-risk-medium/45 bg-risk-medium/12 text-risk-medium-fg dark:text-risk-medium",
  },
  high: {
    label: "High",
    chip: "border-risk-high/45 bg-risk-high/10 text-risk-high-fg dark:text-risk-high",
  },
  insufficient: {
    label: "No clear view",
    chip: "border-border bg-secondary text-muted-foreground",
  },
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
      <ol className="divide-y divide-border">
        {plan.priorities.map((p, i) => {
          const level = LEVEL[p.level];
          return (
            <li
              key={p.water_body_id}
              className="flex items-start gap-3 py-3 first:pt-0 sm:items-center sm:gap-4"
            >
              <span
                className={cn(
                  "flex size-8 shrink-0 items-center justify-center rounded-full text-sm font-semibold tabular-nums",
                  i === 0 ? "bg-primary text-primary-foreground" : "bg-secondary text-foreground",
                )}
              >
                {i + 1}
              </span>
              {/* Phones: the chance goes under the reason, so the reason keeps the width. */}
              <div className="flex min-w-0 flex-1 flex-col gap-2 sm:flex-row sm:items-center sm:gap-4">
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
                    <Link
                      href={`/sessions/${p.session_id}`}
                      className="font-medium underline-offset-4 hover:underline"
                    >
                      {p.water_body}
                    </Link>
                    <span
                      className={cn(
                        "rounded-full border px-2 py-0.5 text-xs font-medium",
                        level.chip,
                      )}
                    >
                      {level.label}
                    </span>
                    {p.drinking_water_source ? <DrinkingWaterBadge /> : null}
                  </div>
                  <p className="mt-1 text-sm text-muted-foreground">{p.reason}</p>
                </div>
                <p className="flex items-baseline gap-2 sm:block sm:w-36 sm:shrink-0 sm:text-right">
                  <span className="block text-2xl font-semibold tabular-nums">
                    {Math.round(p.p_other_band * 100)} %
                  </span>
                  <span className="inline-flex items-center gap-1 text-xs leading-tight text-muted-foreground sm:flex sm:justify-end">
                    chance a lab sample changes the level
                    {/* One explainer per list; the other rows keep its space, so captions align. */}
                    {i === 0 ? (
                      <TermInfo termKey="changeChance" />
                    ) : (
                      <span className="inline-block size-3.5" aria-hidden />
                    )}
                  </span>
                </p>
              </div>
            </li>
          );
        })}
      </ol>
      <details className="group mt-3 text-sm">
        <summary className="cursor-pointer list-none font-medium text-primary marker:hidden">
          How this is ranked
        </summary>
        <p className="mt-2 inline-flex items-center gap-1.5 text-foreground/85">
          In short: a lab sample tells you most where the satellite is least sure.
          <TermInfo termKey="sampleFirst" />
        </p>
        <p className="mt-2 text-muted-foreground">
          By the chance that a lab sample would put the water body in a different risk level than
          the satellite did. Uncertainty: the spread of the last {plan.assumptions.history} scores,
          or {plan.assumptions.sigma_default_points} points with fewer than three, plus{" "}
          {plan.assumptions.drift_points_per_day} points per day since the last satellite look; both
          values are measured against NOAA lab samples for the chlorophyll part of the score (see
          Verified). Drinking-water sources carry weight {plan.assumptions.drinking_water_weight}.{" "}
          {plan.water_bodies_considered} water bodies considered.
        </p>
      </details>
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
    <SectionCard
      glyph={GlyphSampleFirst}
      title="Where to sample first"
      lead="Where a lab sample is most likely to change what the satellite says."
    >
      {plan.isPending ? (
        <Skeleton className="h-32 w-full rounded-md" />
      ) : plan.data ? (
        <SamplingPlanView plan={plan.data} />
      ) : (
        <p className="text-sm text-muted-foreground">The planner is unavailable right now.</p>
      )}
    </SectionCard>
  );
}
