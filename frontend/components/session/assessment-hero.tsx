"use client";

import { motion, useReducedMotion } from "framer-motion";
import { ArrowRight, CalendarDays, History, Satellite } from "lucide-react";
import { useState } from "react";

import { ArtCloudy } from "@/components/art/illustrations";
import { AnimatedNumber } from "@/components/motion/animated-number";
import { ScenePicture } from "@/components/session/scene-picture";
import { env } from "@/lib/env";
import type {
  CitizenSummary,
  Confidence,
  MonitoringSessionDetail,
  Restatement,
  RiskLevel,
} from "@/lib/api-types";
import { formatDate, formatRelative } from "@/lib/format";
import { cn } from "@/lib/utils";
import { TermInfo } from "@/components/ui/term-info";

export const LEVEL_STYLE: Record<
  RiskLevel,
  { label: string; text: string; ring: string; soft: string; dot: string }
> = {
  low: {
    label: "Low",
    text: "text-risk-low-fg dark:text-risk-low",
    ring: "var(--risk-low)",
    soft: "bg-risk-low/12 border-risk-low/35",
    dot: "bg-risk-low",
  },
  medium: {
    label: "Medium",
    text: "text-risk-medium-fg dark:text-risk-medium",
    ring: "var(--risk-medium)",
    soft: "bg-risk-medium/12 border-risk-medium/40",
    dot: "bg-risk-medium",
  },
  high: {
    label: "High",
    text: "text-risk-high-fg dark:text-risk-high",
    ring: "var(--risk-high)",
    soft: "bg-risk-high/10 border-risk-high/40",
    dot: "bg-risk-high",
  },
};

const CONFIDENCE_TEXT: Record<Confidence["level"], string> = {
  high: "High confidence",
  medium: "Medium confidence",
  low: "Low confidence",
  insufficient: "Not enough clear water",
};

/** Score out of 100 as a ring that fills on arrival. */
export function ScoreRing({
  score,
  level,
  size = 88,
}: {
  score: number;
  level: RiskLevel;
  size?: number;
}) {
  const reduce = useReducedMotion();
  const r = 42;
  const c = 2 * Math.PI * r;
  const value = Math.round(score * 100);
  return (
    <div className="relative shrink-0" style={{ width: size, height: size }}>
      <svg viewBox="0 0 100 100" className="size-full -rotate-90" aria-hidden>
        <circle cx="50" cy="50" r={r} fill="none" stroke="var(--border)" strokeWidth="8" />
        <motion.circle
          cx="50"
          cy="50"
          r={r}
          fill="none"
          stroke={LEVEL_STYLE[level].ring}
          strokeWidth="8"
          strokeLinecap="round"
          strokeDasharray={c}
          initial={reduce ? false : { strokeDashoffset: c }}
          animate={{ strokeDashoffset: c * (1 - Math.max(0.02, value / 100)) }}
          transition={{ duration: 1.1, ease: [0.22, 1, 0.36, 1], delay: 0.15 }}
        />
      </svg>
      <div className="absolute inset-0 flex flex-col items-center justify-center">
        <AnimatedNumber
          value={value}
          className="text-2xl leading-none font-semibold tabular-nums"
        />
        <span className="mt-0.5 text-2xs text-muted-foreground">of 100</span>
      </div>
      <span className="sr-only">Risk score {value} out of 100</span>
    </div>
  );
}

function RestatementChip({ restatement }: { restatement: Restatement }) {
  const [open, setOpen] = useState(false);
  const changed = restatement.old_level !== restatement.new_level;
  return (
    <div className="text-sm">
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        aria-expanded={open}
        className="inline-flex items-start gap-1.5 rounded-xl border border-sky-500/40 bg-sky-500/8 px-2.5 py-1 text-left text-xs font-medium text-sky-700 transition-colors hover:bg-sky-500/15 sm:rounded-full dark:text-sky-300"
      >
        <History className="mt-px size-3.5 shrink-0" aria-hidden />
        {/* One run of text, so a narrow screen wraps it as a line, not as columns. */}
        <span>
          Corrected {formatDate(restatement.created_at)}: {(restatement.old_score * 100).toFixed(0)}{" "}
          <ArrowRight className="inline size-3 align-[-2px]" aria-hidden />{" "}
          {(restatement.new_score * 100).toFixed(0)}
          {changed ? ` (${restatement.old_level} → ${restatement.new_level})` : null}
        </span>
      </button>
      {open ? (
        <p className="mt-2 max-w-prose text-sm text-muted-foreground">
          {restatement.reason} AquaLens science {restatement.from_version} →{" "}
          {restatement.to_version}, same satellite image.{" "}
          {restatement.release_url ? (
            <a
              href={restatement.release_url}
              target="_blank"
              rel="noopener noreferrer"
              className="font-medium text-sky-700 underline-offset-4 hover:underline dark:text-sky-300"
            >
              Release notes
            </a>
          ) : null}
        </p>
      ) : null}
    </div>
  );
}

/**
 * The answer, first: the water as the satellite saw it, its risk level, one sentence on what to do,
 * the score and how sure AquaLens is. Everything else on the page explains this panel.
 */
/** Share of the scored water at or above WHO alert level 1 from which a Low result warns about patches. */
export const PATCH_SHARE = 0.1;

/**
 * The extra line when algae reaches the WHO alert level over a real part of the water although the
 * lake's level is Low: the level is kept, and the reader is told where to take care. Medium and High
 * already say the water is at that level, so they get no line. Null when the share is below
 * PATCH_SHARE or unknown, or the level is not Low.
 */
export function patchWarning(
  shareAbove12: number | null | undefined,
  level: RiskLevel | null | undefined,
): string | null {
  if (level !== "low" || shareAbove12 == null || shareAbove12 < PATCH_SHARE) return null;
  const percent = Math.floor(shareAbove12 * 100 + 0.5);
  // "Patches" only while it is less than half the water.
  const lead = percent >= 50 ? "Most of this water reaches" : "Patches of this water reach";
  return `${lead} the WHO alert level (${percent} % of the water scored): avoid green or scummy areas.`;
}

/** The line for a result, or null where the result gives no verdict (unscored, or not water). */
export function resultPatchWarning(
  shareAbove12: number | null | undefined,
  {
    insufficient,
    notWater,
    level,
  }: { insufficient: boolean; notWater: boolean; level: RiskLevel | null | undefined },
): string | null {
  if (insufficient || notWater) return null;
  return patchWarning(shareAbove12, level);
}

export function AssessmentHero({ session }: { session: MonitoringSessionDetail }) {
  const summary: CitizenSummary | null | undefined = session.citizen_summary;
  const risk = session.risk;
  const quality = session.quality;
  const insufficient = quality?.level === "insufficient";
  // A "not water" summary withholds the verdict, so no level beside it either.
  const level = !insufficient && risk && summary?.tone !== "not_water" ? risk.level : null;
  const patch = resultPatchWarning(session.bloom?.share_above_12, {
    insufficient,
    notWater: summary?.tone === "not_water",
    level: risk?.level,
  });
  const style = level ? LEVEL_STYLE[level] : null;
  // Scored pixels (clear water that went into the score), as the confidence card counts them.
  const clearHa = quality ? Math.round(quality.scored_pixels * 0.01) : null;
  const latest = session.restatements?.[0];

  return (
    <section
      aria-label="Assessment result"
      className="overflow-hidden rounded-2xl border border-border bg-card shadow-elev-2"
    >
      <div className="grid grid-cols-1 lg:grid-cols-[1.1fr_1fr]">
        <ScenePicture
          image={session.scene_image}
          geometry={session.water_body.geometry as never}
          overlay={
            session.bloom?.png_url && session.bloom.bbox
              ? {
                  url: `${env.NEXT_PUBLIC_API_URL}${session.bloom.png_url}`,
                  bbox: session.bloom.bbox,
                }
              : null
          }
          level={level}
          alt={`Sentinel-2 image of ${session.water_body.name}`}
          priority
          // On a phone the answer comes first and the picture after it (QA doc 28).
          className="order-2 rounded-none lg:order-1 lg:aspect-auto lg:min-h-full"
        />
        <div className="order-1 flex flex-col gap-5 p-6 sm:p-8 lg:order-2">
          {insufficient ? (
            <div className="flex items-center gap-4">
              <ArtCloudy className="w-28 shrink-0" />
              <div>
                <p className="eyebrow">Result</p>
                <p className="mt-1 text-2xl font-semibold tracking-tight">
                  {summary?.tone === "not_water"
                    ? "Too little water to measure"
                    : "Not enough clear water to score"}
                </p>
              </div>
            </div>
          ) : style && risk ? (
            <div className="flex items-center justify-between gap-4">
              <div className="min-w-0">
                <p className="inline-flex items-center gap-1.5 eyebrow">
                  Risk level <TermInfo termKey="riskLevels" />
                </p>
                <p
                  className={cn(
                    "mt-1 flex items-center gap-2 text-3xl font-semibold tracking-tight sm:text-4xl",
                    style.text,
                  )}
                >
                  <span className={cn("size-3 rounded-full", style.dot)} aria-hidden />
                  {style.label}
                </p>
              </div>
              <ScoreRing score={risk.score} level={risk.level} />
            </div>
          ) : null}

          {summary ? (
            <div className="space-y-2">
              <h2 className="text-xl font-semibold tracking-tight text-balance">
                {summary.headline}
              </h2>
              <p className="text-base leading-relaxed text-foreground/85">{summary.bottom_line}</p>
            </div>
          ) : risk ? (
            <p className="text-base leading-relaxed text-foreground/85">{risk.recommendation}</p>
          ) : null}

          {patch ? (
            <p className="rounded-lg border border-risk-medium/40 bg-risk-medium/10 px-3 py-2 text-sm font-medium text-risk-medium-fg dark:text-risk-medium">
              {patch}
            </p>
          ) : null}

          <div className="mt-auto flex flex-wrap items-center gap-2 text-sm">
            {/* An unscored look already says so in its result line. */}
            {quality && !insufficient ? (
              <span
                className={cn(
                  "inline-flex items-start gap-1.5 rounded-xl border px-2.5 py-1 text-xs font-medium sm:rounded-full",
                  quality.level === "high" || quality.level === "medium"
                    ? "border-border bg-secondary/60"
                    : "border-risk-medium/40 bg-risk-medium/10",
                )}
              >
                <Satellite className="mt-px size-3.5 shrink-0" aria-hidden />
                <span>
                  {CONFIDENCE_TEXT[quality.level]}
                  {clearHa ? (
                    <span className="text-muted-foreground">
                      {" "}
                      · {clearHa.toLocaleString()} ha of clear water scored
                    </span>
                  ) : null}
                </span>
                <TermInfo termKey="confidence" className="mt-0.5" />
              </span>
            ) : null}
            {session.scene_capture_date ? (
              <span className="inline-flex items-center gap-1.5 rounded-full border border-border px-2.5 py-1 text-xs font-medium">
                <CalendarDays className="size-3.5" aria-hidden />
                Seen {formatDate(session.scene_capture_date)}
                <span className="text-muted-foreground">
                  · {formatRelative(session.scene_capture_date)}
                </span>
                <TermInfo termKey="seenAgo" />
              </span>
            ) : null}
          </div>
          {latest ? <RestatementChip restatement={latest} /> : null}
        </div>
      </div>
    </section>
  );
}
