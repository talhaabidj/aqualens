"use client";

import dynamic from "next/dynamic";
import { useEffect, useState } from "react";

import type { GeoJSONPolygon } from "@/lib/api-types";
import { cn } from "@/lib/utils";

const MiniMap = dynamic(() => import("@/components/map/mini-map").then((m) => m.MiniMap), {
  ssr: false,
});

/**
 * The AOI preview, mounted once the browser is idle. MapLibre is about 1 MB of script: loading it
 * with the page delayed the assessment's own text (Lighthouse: largest contentful paint). Until
 * then a box of the same size and colour holds the place, so nothing shifts.
 */
export function LazyMiniMap({
  polygon,
  className,
}: {
  polygon: GeoJSONPolygon;
  className?: string;
}) {
  const [ready, setReady] = useState(false);
  useEffect(() => {
    if ("requestIdleCallback" in window) {
      const handle = window.requestIdleCallback(() => setReady(true), { timeout: 2000 });
      return () => window.cancelIdleCallback(handle);
    }
    const timer = setTimeout(() => setReady(true), 300);
    return () => clearTimeout(timer);
  }, []);
  if (ready) return <MiniMap polygon={polygon} className={className} />;
  return (
    <div
      aria-hidden
      style={{ backgroundColor: "#f4efe9" }}
      className={cn("h-40 w-full rounded-md border border-border", className)}
    />
  );
}
