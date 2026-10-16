import { CloudOff, Eye, FlaskConical } from "lucide-react";

import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { TermInfo } from "@/components/ui/term-info";
import type { Confidence, RiskAssessment } from "@/lib/api-types";
import { cn } from "@/lib/utils";

const LEVEL_STYLE: Record<Confidence["level"], string> = {
  high: "bg-risk-low/15 text-risk-low",
  medium: "bg-risk-medium/15 text-risk-medium",
  low: "bg-risk-high/15 text-risk-high-fg",
  insufficient: "bg-muted text-muted-foreground",
};

const WHO_LEVELS = [12, 24] as const;

/** The 90 % range of the score in points, field-evidence bonus included. */
export function scoreRange(
  quality: Confidence,
  risk: RiskAssessment | null,
): [number, number] | null {
  if (!quality.hazard_ci) return null;
  const bonus = Number(risk?.contributors?.__evidence_bonus ?? 0);
  const [lo, hi] = quality.hazard_ci.map((v) => Math.round(Math.min(1, v + bonus) * 100));
  return [lo!, hi!];
}

/** Hectares of clear water the score was computed over (10 m pixels: 100 per hectare). */
export function hectares(pixels: number): string {
  const ha = pixels / 100;
  return ha >= 10 ? `${Math.round(ha)} ha` : `${ha.toFixed(1)} ha`;
}

function whoBand(chla: number): string {
  if (chla >= WHO_LEVELS[1]) return "above WHO alert level 2";
  if (chla >= WHO_LEVELS[0]) return "above WHO alert level 1";
  return "below the WHO alert levels";
}

/**
 * How well the satellite saw the water, next to the score and never inside it: the confidence
 * level and its reasons, the score's likely range, and the experimental chlorophyll-a estimate.
 * With too little clear water there is no score at all, and this card says so instead.
 */
export function ConfidenceCard({
  quality,
  risk,
}: {
  quality: Confidence;
  risk: RiskAssessment | null;
}) {
  const insufficient = quality.level === "insufficient";
  const range = insufficient ? null : scoreRange(quality, risk);
  return (
    <Card>
      <CardHeader>
        <CardTitle className="inline-flex items-center gap-2 text-lg">
          {insufficient ? (
            <CloudOff className="size-4 text-muted-foreground" aria-hidden />
          ) : (
            <Eye className="size-4 text-aqua-500" aria-hidden />
          )}
          {insufficient ? "Not enough clear water to score" : "How well the satellite saw it"}
          <TermInfo termKey="confidence" />
        </CardTitle>
      </CardHeader>
      <CardContent className="space-y-4">
        <div className="flex flex-wrap items-center gap-2">
          <span
            className={cn(
              "rounded-full px-2.5 py-0.5 font-mono text-2xs tracking-wider uppercase",
              LEVEL_STYLE[quality.level],
            )}
          >
            {insufficient ? "No score" : `${quality.level} confidence`}
          </span>
          <span className="text-xs text-muted-foreground">
            {hectares(quality.scored_pixels)} of clear water scored
            {quality.cloud_fraction
              ? ` · ${Math.round(quality.cloud_fraction * 100)}% under cloud`
              : ""}
          </span>
        </div>

        {quality.reasons.length ? (
          <ul className="space-y-1.5 text-sm text-foreground/85">
            {quality.reasons.map((r) => (
              <li key={r} className="flex gap-2">
                <span
                  className="mt-2 size-1 shrink-0 rounded-full bg-muted-foreground"
                  aria-hidden
                />
                <span>{r.charAt(0).toUpperCase() + r.slice(1)}.</span>
              </li>
            ))}
          </ul>
        ) : (
          <p className="text-sm text-muted-foreground">
            Clear view: no cloud, glint or shoreline mixing over the water that was scored.
          </p>
        )}

        {!insufficient ? (
          <dl className="grid gap-3 sm:grid-cols-2">
            {range ? (
              <div className="rounded-md border border-border bg-surface-1 p-3">
                <dt className="inline-flex items-center gap-1 font-mono text-2xs tracking-wider text-muted-foreground uppercase">
                  Likely range
                  <TermInfo termKey="scoreRange" />
                </dt>
                <dd className="mt-1 font-mono text-lg tabular-nums">
                  {range[0] === range[1] ? range[0] : `${range[0]}–${range[1]}`}
                  <span className="text-sm text-muted-foreground"> / 100</span>
                </dd>
              </div>
            ) : null}
            {quality.chla_ug_l !== null ? (
              <div className="rounded-md border border-border bg-surface-1 p-3">
                <dt className="inline-flex items-center gap-1 font-mono text-2xs tracking-wider text-muted-foreground uppercase">
                  <FlaskConical className="size-3" aria-hidden />
                  Chlorophyll-a, estimated
                  <TermInfo termKey="chla" />
                </dt>
                <dd className="mt-1 font-mono text-lg tabular-nums">
                  ≈ {quality.chla_ug_l.toFixed(0)}
                  <span className="text-sm text-muted-foreground"> µg/L</span>
                </dd>
                <dd className="text-xs text-muted-foreground">
                  {whoBand(quality.chla_ug_l)} · experimental
                </dd>
              </div>
            ) : null}
          </dl>
        ) : (
          <p className="text-sm text-muted-foreground">
            No risk level is given for this look. Try again after the next clear satellite pass, or
            check locally.
          </p>
        )}
      </CardContent>
    </Card>
  );
}
