import { Check } from "lucide-react";
import Link from "next/link";

import { ScenePicture } from "@/components/session/scene-picture";
import { DrinkingWaterBadge } from "@/components/water-body/drinking-water-badge";
import type { MonitoringSessionListItem, RiskLevel, WaterBody } from "@/lib/api-types";
import { formatRelative } from "@/lib/format";
import { pointToLatLng, waterBodyTitle } from "@/lib/location";
import { cn } from "@/lib/utils";

const LEVEL: Record<RiskLevel, { label: string; chip: string }> = {
  low: { label: "Low", chip: "bg-risk-low text-risk-low-fg" },
  medium: { label: "Medium", chip: "bg-risk-medium text-risk-medium-fg" },
  high: { label: "High", chip: "bg-risk-high-solid text-white" },
};

/**
 * One water body as a card: its latest satellite picture with the outline, its level and score,
 * and when the satellite last saw it. Links to the water body's page.
 */
export function WaterCard({
  body,
  latest,
  priority,
  selected,
  onSelect,
}: {
  body: WaterBody;
  latest: MonitoringSessionListItem | null;
  priority?: boolean;
  /** Selection mode: the card toggles instead of opening the water body. */
  selected?: boolean;
  onSelect?: () => void;
}) {
  const centroid = pointToLatLng(body.centroid);
  const title = waterBodyTitle({ name: body.name, lat: centroid?.lat, lng: centroid?.lng });
  const unscored = latest?.confidence === "insufficient";
  const level = !unscored ? latest?.risk_level : null;
  const content = (
    <>
      <div className="relative">
        <ScenePicture
          image={latest?.scene_image}
          geometry={body.geometry as never}
          level={level}
          alt={`Satellite image of ${title}`}
          priority={priority}
          caption={false}
          className="rounded-none"
        />
        {level ? (
          <span
            className={cn(
              "absolute top-3 left-3 rounded-full px-2.5 py-1 text-xs font-semibold shadow-elev-2",
              LEVEL[level].chip,
            )}
          >
            {LEVEL[level].label}
            {latest?.risk_score !== null && latest?.risk_score !== undefined
              ? ` · ${Math.round(latest.risk_score * 100)}`
              : null}
          </span>
        ) : unscored ? (
          <span className="absolute top-3 left-3 rounded-full bg-background/90 px-2.5 py-1 text-xs font-medium shadow-elev-2">
            No clear view
          </span>
        ) : null}
      </div>
      <div className="space-y-1 p-4">
        <div className="flex items-start justify-between gap-2">
          <h3
            className="line-clamp-2 font-semibold tracking-tight group-hover:text-primary"
            title={title}
          >
            {title}
          </h3>
          {body.drinking_water_source ? <DrinkingWaterBadge /> : null}
        </div>
        <p className="text-sm text-muted-foreground">
          {latest?.scene_capture_date
            ? `Seen by satellite ${formatRelative(latest.scene_capture_date)}`
            : "Not assessed yet"}
        </p>
      </div>
    </>
  );
  const frame =
    "group lift block overflow-hidden rounded-xl border bg-card text-left focus-visible:outline-none";
  if (onSelect) {
    return (
      <button
        type="button"
        onClick={onSelect}
        aria-pressed={selected}
        aria-label={`${selected ? "Unselect" : "Select"} ${title}`}
        className={cn(
          frame,
          "relative w-full",
          selected ? "border-primary ring-2 ring-primary" : "border-border",
        )}
      >
        {content}
        <span
          className={cn(
            "absolute top-3 right-3 flex size-6 items-center justify-center rounded-md border-2 shadow-elev-2",
            selected
              ? "border-primary bg-primary text-primary-foreground"
              : "border-white bg-black/30",
          )}
          aria-hidden
        >
          {selected ? <Check className="size-4" /> : null}
        </span>
      </button>
    );
  }
  return (
    <Link href={`/water-bodies/${body.id}`} className={cn(frame, "border-border")}>
      {content}
    </Link>
  );
}
