"use client";

import { Droplets, Square } from "lucide-react";

import type { SurfaceWaterSnap } from "@/lib/api-types";
import { formatArea } from "@/lib/format";
import { cn } from "@/lib/utils";

export type AoiMode = "lake" | "square";

type Props = {
  /** Null until the user picks a point. */
  locationLabel: string | null;
  /** Half-side of the fallback square around the pin, km. */
  bufferKm: number;
  mode: AoiMode;
  onModeChange: (mode: AoiMode) => void;
  snap: SurfaceWaterSnap | null | undefined;
  snapStatus: "idle" | "pending" | "success" | "error";
  /** Area of the AOI currently in use, km². */
  areaKm2: number;
  /** How many lakes already on the service are shown as dots on the map. */
  knownLakes?: number;
  /** The outline is the one saved for a lake already on AquaLens (picked from its dot). */
  savedOutline?: boolean;
};

/**
 * Map overlay that explains the current area of interest: the traced lake outline (JRC Global
 * Surface Water) or the fallback square around the pin, with a switch between the two.
 */
export function AoiStatusCard({
  locationLabel,
  bufferKm,
  mode,
  onModeChange,
  snap,
  snapStatus,
  areaKm2,
  knownLakes = 0,
  savedOutline = false,
}: Props) {
  if (locationLabel === null) {
    return (
      <Shell>
        <Eyebrow>Pick the water</Eyebrow>
        <p className="mt-0.5 text-foreground/85">
          Tap a lake, reservoir or river on the map, or search for it
          {knownLakes ? "; the dots are lakes already on AquaLens" : ""}. AquaLens draws its outline
          for you.
        </p>
      </Shell>
    );
  }

  const usingLake = mode === "lake" && Boolean(snap);
  const fallbackNote =
    snapStatus === "pending"
      ? null
      : snapStatus === "error"
        ? "Water map unavailable right now"
        : snap === null
          ? "No mapped water within 1 km"
          : null;

  return (
    <Shell>
      <Eyebrow>
        {snapStatus === "pending"
          ? "Finding the water body…"
          : usingLake
            ? "Lake outline"
            : `${bufferKm * 2} km square`}
      </Eyebrow>
      <p className="mt-0.5 font-mono text-foreground">{locationLabel}</p>

      {snapStatus === "pending" ? (
        <div className="mt-1.5 h-3 w-40 animate-pulse rounded bg-surface-2" aria-hidden />
      ) : (
        <p className="mt-0.5 font-medium">
          ≈ {formatArea(areaKm2)}
          {usingLake && snap && snap.permanent_fraction !== null ? (
            <span className="font-normal text-muted-foreground">
              {" · "}
              {snap.permanent_fraction >= 0.5 ? "water most of the year" : "seasonal water"}
            </span>
          ) : null}
        </p>
      )}

      {usingLake && snap ? (
        <ul className="space-y-0.5 mt-1 text-muted-foreground">
          {snap.distance_m > 0 ? (
            <li>Snapped to the nearest shore, {Math.round(snap.distance_m)} m away</li>
          ) : null}
          {snap.clipped ? <li>Large lake: clipped to a square around your tap</li> : null}
          {snap.permanent_fraction !== null && snap.permanent_fraction < 0.5 ? (
            <li>Mostly seasonal water; it can be dry in some months</li>
          ) : null}
          {snap.source === "osm" ? (
            <li>Outline from OpenStreetMap: not in the JRC water map</li>
          ) : null}
        </ul>
      ) : null}
      {fallbackNote ? (
        <p className="mt-1 text-muted-foreground">
          {fallbackNote}; using a {bufferKm * 2} km square instead.
        </p>
      ) : null}

      {snap ? (
        <div
          role="radiogroup"
          aria-label="Area of interest shape"
          className="pointer-events-auto mt-2 inline-flex rounded-md border border-border bg-surface-1 p-0.5"
        >
          <ModeButton
            selected={mode === "lake"}
            onClick={() => onModeChange("lake")}
            icon={<Droplets className="h-3.5 w-3.5" aria-hidden />}
          >
            Lake outline
          </ModeButton>
          <ModeButton
            selected={mode === "square"}
            onClick={() => onModeChange("square")}
            icon={<Square className="h-3.5 w-3.5" aria-hidden />}
          >
            {bufferKm * 2} km square
          </ModeButton>
        </div>
      ) : null}

      {usingLake && snap ? (
        <p className="mt-1.5 text-2xs text-muted-foreground">
          {savedOutline
            ? "Outline: the one this lake was checked with before"
            : snap.source === "osm"
              ? "Outline: © OpenStreetMap contributors (ODbL)"
              : "Outline: JRC Global Surface Water"}
          {snap.eroded ? `, set ${snap.source === "osm" ? 10 : 30} m back from the shore` : null}
        </p>
      ) : null}
    </Shell>
  );
}

function Shell({ children }: { children: React.ReactNode }) {
  return (
    <div className="pointer-events-none absolute top-4 left-4 max-w-xs rounded-md border border-border bg-card px-3 py-2 text-xs text-foreground shadow-elev-2">
      {children}
    </div>
  );
}

function Eyebrow({ children }: { children: React.ReactNode }) {
  return <p className="eyebrow">{children}</p>;
}

function ModeButton({
  selected,
  onClick,
  icon,
  children,
}: {
  selected: boolean;
  onClick: () => void;
  icon: React.ReactNode;
  children: React.ReactNode;
}) {
  return (
    <button
      type="button"
      role="radio"
      aria-checked={selected}
      onClick={onClick}
      className={cn(
        "inline-flex items-center gap-1.5 rounded px-2 py-1 text-xs transition-colors",
        "focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-hidden",
        selected
          ? "bg-primary text-primary-foreground"
          : "text-muted-foreground hover:bg-surface-2 hover:text-foreground",
      )}
    >
      {icon}
      {children}
    </button>
  );
}
