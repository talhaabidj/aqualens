"use client";

import Image from "next/image";
import { useState } from "react";

import { ArtSatelliteReads } from "@/components/art/illustrations";
import type { RiskLevel, SceneImage } from "@/lib/api-types";
import { sceneImageAt } from "@/lib/scene-image";
import { cn } from "@/lib/utils";

type Polygon = { type: string; coordinates: number[][][] };

const OUTLINE: Record<RiskLevel | "none", string> = {
  low: "var(--risk-low)",
  medium: "var(--risk-medium)",
  high: "var(--risk-high)",
  none: "var(--aqua-300)",
};

/** The outline as an SVG path in the picture's own 0–100 coordinates. */
function outlinePath(
  geometry: Polygon | null | undefined,
  bbox: SceneImage["bbox"],
): string | null {
  const ring = geometry?.type === "Polygon" ? geometry.coordinates?.[0] : null;
  if (!ring || ring.length < 3) return null;
  const [minx, miny, maxx, maxy] = bbox;
  const points = ring.map(([lon = 0, lat = 0]) => {
    const x = ((lon - minx) / (maxx - minx)) * 100;
    const y = ((maxy - lat) / (maxy - miny)) * 100;
    return `${x.toFixed(2)},${y.toFixed(2)}`;
  });
  return `M${points.join("L")}Z`;
}

/**
 * The water as the satellite saw it: a true-colour crop of the Sentinel-2 scene the assessment
 * used, with the assessed outline drawn on top in the colour of its risk level. Fades in once the
 * picture has loaded; without a real scene (or if the picture cannot load) an illustration stands in.
 */
export function ScenePicture({
  image,
  geometry,
  level,
  alt,
  priority,
  className,
  showOutline = true,
  caption = true,
  renderWidth,
}: {
  image?: SceneImage | null;
  geometry?: Polygon | null;
  level?: RiskLevel | null;
  alt: string;
  priority?: boolean;
  className?: string;
  showOutline?: boolean;
  caption?: boolean;
  /** Pixels wide to render the picture at, for small places (thumbnails); full size if unset. */
  renderWidth?: number;
}) {
  const [loaded, setLoaded] = useState(false);
  const [failed, setFailed] = useState(false);
  const path = image && showOutline ? outlinePath(geometry, image.bbox) : null;
  const stroke = OUTLINE[level ?? "none"];

  return (
    <div
      className={cn(
        "relative aspect-[3/2] overflow-hidden rounded-lg bg-[var(--art-bg)]",
        className,
      )}
    >
      {image && !failed ? (
        <>
          {!loaded ? (
            <div className="absolute inset-0 animate-shimmer shimmer" aria-hidden />
          ) : null}
          <Image
            src={renderWidth ? sceneImageAt(image.url, renderWidth) : image.url}
            alt={alt}
            fill
            unoptimized
            priority={priority}
            sizes="(min-width: 1024px) 50vw, 100vw"
            onLoad={() => setLoaded(true)}
            onError={() => setFailed(true)}
            className={cn(
              "object-cover transition-[opacity,transform] duration-700 ease-[var(--ease-brand)]",
              loaded ? "scale-100 opacity-100" : "scale-[1.03] opacity-0",
            )}
          />
          {path ? (
            <svg
              viewBox="0 0 100 100"
              preserveAspectRatio="none"
              className={cn(
                "pointer-events-none absolute inset-0 size-full transition-opacity delay-200 duration-700",
                loaded ? "opacity-100" : "opacity-0",
              )}
              aria-hidden
            >
              <path
                d={path}
                fill={stroke}
                fillOpacity={0.12}
                stroke={stroke}
                strokeWidth={2}
                vectorEffect="non-scaling-stroke"
                strokeLinejoin="round"
              />
            </svg>
          ) : null}
          {caption ? (
            <span className="absolute bottom-2 left-2 rounded-xs bg-black/55 px-1.5 py-0.5 text-2xs text-white/90 backdrop-blur-sm">
              Sentinel-2 · Copernicus
            </span>
          ) : null}
        </>
      ) : (
        <div className="absolute inset-0 flex items-center justify-center">
          <ArtSatelliteReads className="w-1/2 max-w-48" />
        </div>
      )}
    </div>
  );
}
