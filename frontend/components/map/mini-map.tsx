"use client";

import {
  Map as MapLibreMapClass,
  type Map as MapLibreMap,
  type StyleSpecification,
} from "maplibre-gl";
import { useEffect, useRef } from "react";

import type { GeoJSONPolygon } from "@/lib/api-types";
import { polygonBounds } from "@/lib/geo";
import { configureMaplibre } from "@/lib/maplibre";
import { cn } from "@/lib/utils";

// The basemap style is bundled inline so every preview starts from the same
// in-memory definition. This eliminates the per-card race where some cards
// would fall back to a dark grid because a style fetch lost a race with
// MapLibre's load timeout. It is a deliberately quiet, water-first rendering of
// OpenFreeMap vector tiles (OpenStreetMap data, no API key): water in the brand
// teal, land in the card's warm neutral, roads only for orientation.
const INLINE_STYLE: StyleSpecification = {
  version: 8,
  sources: {
    openmaptiles: { type: "vector", url: "https://tiles.openfreemap.org/planet" },
  },
  layers: [
    { id: "background", type: "background", paint: { "background-color": "#f4efe9" } },
    {
      id: "landcover",
      type: "fill",
      source: "openmaptiles",
      "source-layer": "landcover",
      filter: ["in", ["get", "class"], ["literal", ["wood", "grass", "farmland", "wetland"]]],
      paint: { "fill-color": "#e6ead9", "fill-opacity": 0.6 },
    },
    {
      id: "water",
      type: "fill",
      source: "openmaptiles",
      "source-layer": "water",
      paint: { "fill-color": "#b9e1e8" },
    },
    {
      id: "waterway",
      type: "line",
      source: "openmaptiles",
      "source-layer": "waterway",
      paint: {
        "line-color": "#9fd3dd",
        "line-width": ["interpolate", ["linear"], ["zoom"], 8, 0.5, 14, 2],
      },
    },
    {
      id: "roads",
      type: "line",
      source: "openmaptiles",
      "source-layer": "transportation",
      filter: ["in", ["get", "class"], ["literal", ["motorway", "trunk", "primary", "secondary"]]],
      paint: {
        "line-color": "#ffffff",
        "line-width": ["interpolate", ["linear"], ["zoom"], 8, 0.6, 14, 2.5],
      },
    },
  ],
};

export function MiniMap({ polygon, className }: { polygon: GeoJSONPolygon; className?: string }) {
  const ref = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<MapLibreMap | null>(null);

  useEffect(() => {
    if (!ref.current || mapRef.current) return;

    configureMaplibre();
    const [minX, minY, maxX, maxY] = polygonBounds(polygon);
    const map = new MapLibreMapClass({
      container: ref.current,
      style: INLINE_STYLE,
      // Start at the water body: a world view first would download ~2.6 MB of zoom-2 tiles that
      // are replaced a moment later.
      bounds: [
        [minX, minY],
        [maxX, maxY],
      ],
      fitBoundsOptions: { padding: 24 },
      interactive: false,
      // OpenStreetMap data (ODbL): the credit stays visible, even on a small card.
      attributionControl: { compact: false },
    });
    mapRef.current = map;

    map.once("load", () => {
      map.resize();
      const sourceId = "aoi";
      map.addSource(sourceId, {
        type: "geojson",
        data: { type: "Feature", geometry: polygon, properties: {} },
      });
      map.addLayer({
        id: "aoi-fill",
        type: "fill",
        source: sourceId,
        paint: { "fill-color": "#0ea5b7", "fill-opacity": 0.25 },
      });
      map.addLayer({
        id: "aoi-line",
        type: "line",
        source: sourceId,
        paint: { "line-color": "#0ea5b7", "line-width": 2 },
      });
      // Again after the resize above, in case the card's size changed since the map was created.
      map.fitBounds(
        [
          [minX, minY],
          [maxX, maxY],
        ],
        { padding: 24, animate: false },
      );
    });

    const observer = new ResizeObserver(() => map.resize());
    observer.observe(ref.current);

    return () => {
      observer.disconnect();
      if (mapRef.current === map) {
        map.remove();
        mapRef.current = null;
      }
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  return (
    <div
      ref={ref}
      role="img"
      aria-label="Polygon preview"
      // The basemap's own `background` layer paints this same colour, so even
      // before tiles arrive the card stays visually consistent with every
      // other card in the grid.
      style={{ backgroundColor: "#f4efe9" }}
      className={cn("h-40 w-full overflow-hidden rounded-md border border-border", className)}
    />
  );
}
