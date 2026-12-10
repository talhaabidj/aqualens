import { GlyphConfidence, GlyphLab, GlyphRain } from "@/components/art/glyphs";
import { SectionCard } from "@/components/app/section-card";
import { TermInfo } from "@/components/ui/term-info";
import type { Bloom, Confidence } from "@/lib/api-types";
import { SCIENCE } from "@/lib/science";
import { cn } from "@/lib/utils";

const LEVEL_STYLE: Record<Confidence["level"], string> = {
  high: "bg-risk-low/15 text-risk-low-fg dark:text-risk-low",
  medium: "bg-risk-medium/15 text-risk-medium-fg dark:text-risk-medium",
  low: "bg-risk-high/15 text-risk-high-fg",
  insufficient: "bg-muted text-muted-foreground",
};

const WHO_LEVELS = [12, 24] as const;

/**
 * How far lab samples of the same water land from a score, in points (RMS over the NOAA match-ups,
 * the figure the sampling planner uses). Shown instead of the pixel bootstrap, which only says how
 * the score varies across the image's pixels and is far narrower than the real uncertainty.
 */
export const LAB_ACCURACY_POINTS = Math.round(SCIENCE.confidence.lab_rms_points);

/** Hectares of clear water the score was computed over (10 m pixels: 100 per hectare). */
export function hectares(pixels: number): string {
  const ha = pixels / 100;
  return ha >= 10 ? `${Math.round(ha)} ha` : `${ha.toFixed(1)} ha`;
}

function whoBand(chla: number): string {
  if (chla >= WHO_LEVELS[1]) return "like WHO alert level 2 (High)";
  if (chla >= WHO_LEVELS[0]) return "like WHO alert level 1 (Medium)";
  // No tier name here: below level 1 the result can still be Medium (murky or weedy water), while
  // at or above it the score is always Medium or higher (the hazard is the larger reading).
  return "below WHO alert level 1";
}

/**
 * The estimate as shown: tenths, rounded down, without a trailing ".0". Rounding to the nearest
 * whole number turned 11.5 into "12" beside "below WHO alert level 1 (12)"; rounding down keeps the
 * figure on the same side of the 12 and 24 µg/L lines as the band printed under it.
 */
export function chlaText(value: number): string {
  const tenths = Math.floor(value * 10 + 1e-9) / 10;
  return Number.isInteger(tenths) ? String(tenths) : tenths.toFixed(1);
}

/** "34 %" of the scored water at or above WHO alert level 1; "under 1 %" when some but few. */
export function bloomExtentText(bloom: Bloom): string {
  return shareText(bloom.share_above_12);
}

/** A share of the scored water as a percentage: "0 %", "under 1 %" when some but few, else rounded. */
export function shareText(share: number): string {
  const pct = share * 100;
  if (pct === 0) return "0 %";
  if (pct < 1) return "under 1 %";
  return `${Math.round(pct)} %`;
}

/**
 * How well the satellite saw the water, next to the score and never inside it: the confidence
 * level and its reasons, how close lab tests come to the score, and the experimental chlorophyll-a
 * estimate.
 * With too little clear water there is no score at all, and this card says so instead.
 */
export function ConfidenceCard({ quality, bloom }: { quality: Confidence; bloom?: Bloom | null }) {
  const insufficient = quality.level === "insufficient";
  return (
    <SectionCard
      id="confidence-heading"
      glyph={insufficient ? GlyphRain : GlyphConfidence}
      title={
        <span className="inline-flex items-center gap-2">
          {insufficient ? "Not enough clear water to score" : "How well the satellite saw it"}
          <TermInfo termKey="confidence" />
        </span>
      }
    >
      <div className="space-y-4">
        <div className="flex flex-wrap items-center gap-2">
          <span className={cn("rounded-full px-2.5 py-0.5 eyebrow", LEVEL_STYLE[quality.level])}>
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
            <div className="rounded-md border border-border bg-surface-1 p-3">
              <dt className="inline-flex items-center gap-1 eyebrow">
                Lab-checked accuracy
                <TermInfo termKey="labAccuracy" />
              </dt>
              <dd className="mt-1 font-mono text-lg tabular-nums">
                ± {LAB_ACCURACY_POINTS}
                <span className="text-sm text-muted-foreground"> points</span>
              </dd>
              <dd className="text-xs text-muted-foreground">
                lab tests came this close to the algae reading on{" "}
                {Math.round(SCIENCE.confidence.lab_within_rms_share * 100)}% of samples
              </dd>
            </div>
            {bloom && bloom.pixels > 0 ? (
              <div className="rounded-md border border-border bg-surface-1 p-3">
                <dt className="inline-flex items-center gap-1 eyebrow">Where the algae is</dt>
                <dd className="mt-1 font-mono text-lg tabular-nums">{bloomExtentText(bloom)}</dd>
                <dd className="text-xs text-muted-foreground">
                  of the scored water at or above WHO alert level 1 (12 µg/L)
                  {bloom.share_above_24 > 0
                    ? `; ${shareText(bloom.share_above_24)} at or above level 2 (24)`
                    : ""}
                  {bloom.png_url ? " · shown on the picture" : ""}
                </dd>
              </div>
            ) : null}
            {quality.chla_ug_l !== null ? (
              <div className="rounded-md border border-border bg-surface-1 p-3">
                <dt className="inline-flex items-center gap-1 eyebrow">
                  <GlyphLab className="size-6" />
                  Chlorophyll-a, estimated
                  <TermInfo termKey="chla" />
                </dt>
                <dd className="mt-1 font-mono text-lg tabular-nums">
                  ≈ {chlaText(quality.chla_ug_l)}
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
      </div>
    </SectionCard>
  );
}
