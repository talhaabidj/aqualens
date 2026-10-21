import { AlertTriangle, Droplet, Mountain } from "lucide-react";

import type { AOIType } from "@/lib/api-types";
import { cn } from "@/lib/utils";

/**
 * The water-fraction check (share of pixels passing NDWI > 0 and MNDWI > 0). Only water pixels
 * are ever scored; the banner says how little of the area that is, so a mostly-land outline is
 * not read as a reading of the whole area.
 */
export function AOIBanner({
  aoiType,
  waterFraction,
  className,
}: {
  aoiType: AOIType | null;
  waterFraction: number | null;
  className?: string;
}) {
  if (!aoiType || aoiType === "water") return null;

  const isLand = aoiType === "land";
  const Icon = isLand ? Mountain : AlertTriangle;
  const fractionLabel =
    waterFraction !== null ? `${Math.round(waterFraction * 100)}% water pixels` : null;

  return (
    <div
      role="alert"
      className={cn(
        "flex items-start gap-3 rounded-md border px-4 py-3 text-sm",
        isLand
          ? "border-risk-high/40 bg-risk-high/10 text-risk-high-fg dark:text-risk-high"
          : "border-risk-medium/40 bg-risk-medium/10 text-risk-medium-fg dark:text-risk-medium",
        className,
      )}
    >
      <Icon className={cn("mt-0.5 size-5 shrink-0")} aria-hidden />
      <div className="space-y-1">
        <p className="font-semibold">
          {isLand ? "This area is mostly land" : "This area is part water, part land"}
        </p>
        <p className="text-foreground/85">
          {isLand
            ? "Less than 20% of it passes the water test. Only those water pixels are scored, away from the shore, so a verdict is about that water, and with too few there is no score. Check that the outline covers the water body you mean."
            : "Only the water part is scored and its shore pixels are left out, so the land does not change the score and the verdict is about that water. Fewer water pixels can lower the confidence."}
        </p>
        {fractionLabel ? <p className="eyebrow">{fractionLabel}</p> : null}
      </div>
    </div>
  );
}

/** Compact pill-style version for chips and metadata strips. */
export function AOITypeBadge({
  aoiType,
  className,
}: {
  aoiType: AOIType | null;
  className?: string;
}) {
  if (!aoiType) return null;
  const Icon = aoiType === "land" ? Mountain : Droplet;
  const tone =
    aoiType === "land"
      ? "border-risk-high/45 bg-risk-high/15 text-risk-high-fg dark:text-risk-high"
      : aoiType === "mixed"
        ? "border-risk-medium/45 bg-risk-medium/15 text-risk-medium-fg dark:text-risk-medium"
        : "border-risk-low/45 bg-risk-low/15 text-risk-low-fg dark:text-risk-low";
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-2xs font-medium tracking-wider uppercase",
        tone,
        className,
      )}
    >
      <Icon className="size-3" aria-hidden />
      {aoiType === "water" ? "Water AOI" : aoiType === "mixed" ? "Mixed AOI" : "Land AOI"}
    </span>
  );
}
