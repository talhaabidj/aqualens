"use client";

/**
 * The water bodies already on this service, as dots on the New assessment map. A visitor can tap
 * one instead of finding a lake at country zoom (QA doc 28). The pick carries the lake's saved
 * outline, so it is assessed again with the same shape and joins its water body rather than being
 * added twice (the API matches outlines that overlap by 90 %).
 */
import { useEffect, useRef } from "react";
import type { GeoJSONSource, Map as MapLibreMap, MapLayerMouseEvent } from "maplibre-gl";
import { useQuery } from "@tanstack/react-query";

import { api } from "@/lib/api-client";
import type { WaterBody } from "@/lib/api-types";
import { queryKeys } from "@/lib/query-keys";

const SOURCE_ID = "known-lakes";
const LAYER_ID = "known-lakes-dots";

export type KnownLakePick = { lng: number; lat: number; name: string; lake: WaterBody };

/** Whether a tap at ``lngLat`` landed on a known-lake dot (the dot's own handler then picks it). */
export function hitsKnownLake(map: MapLibreMap, lngLat: { lng: number; lat: number }): boolean {
  try {
    if (!map.getLayer(LAYER_ID)) return false;
    return (
      map.queryRenderedFeatures(map.project([lngLat.lng, lngLat.lat]), { layers: [LAYER_ID] })
        .length > 0
    );
  } catch {
    return false; // style swapping
  }
}

export function useKnownLakes(
  map: MapLibreMap | null,
  onPick: (pick: KnownLakePick) => void,
  /** Frame the dots once on arrival, unless the map starts near home or a point is already picked. */
  frame: boolean,
): number {
  const lakes = useQuery({
    queryKey: queryKeys.waterBodies,
    queryFn: () => api.listWaterBodies(),
    staleTime: 60 * 1000,
  });
  const pickRef = useRef(onPick);
  useEffect(() => {
    pickRef.current = onPick;
  }, [onPick]);
  const framed = useRef(false);

  const known = (lakes.data ?? []).filter((wb) => wb.centroid?.coordinates?.length === 2);
  const byId = useRef(new Map<string, WaterBody>());
  useEffect(() => {
    byId.current = new Map((lakes.data ?? []).map((wb) => [wb.id, wb]));
  }, [lakes.data]);
  const features = known.map((wb) => ({
    type: "Feature" as const,
    geometry: wb.centroid!,
    properties: { id: wb.id, name: wb.name },
  }));
  const key = features.map((f) => f.properties.id + f.geometry.coordinates.join()).join("|");

  useEffect(() => {
    if (!map || !features.length) return;
    const data = { type: "FeatureCollection" as const, features };
    const sync = () => {
      let source: GeoJSONSource | undefined;
      try {
        source = map.getSource(SOURCE_ID) as GeoJSONSource | undefined;
      } catch {
        return; // style swapping
      }
      if (source) {
        source.setData(data);
        return;
      }
      map.addSource(SOURCE_ID, { type: "geojson", data });
      map.addLayer({
        id: LAYER_ID,
        type: "circle",
        source: SOURCE_ID,
        paint: {
          "circle-radius": 7,
          "circle-color": "#0e7490",
          "circle-stroke-color": "#ffffff",
          "circle-stroke-width": 2,
        },
      });
    };
    const click = (e: MapLayerMouseEvent) => {
      // The saved record, not the rendered point: tile coordinates are rounded (by ~0.02° at
      // world zoom), and the saved outline is what the API matches the new check against.
      const lake = byId.current.get(String(e.features?.[0]?.properties?.id ?? ""));
      const [lng, lat] = lake?.centroid?.coordinates ?? [];
      if (!lake || lng === undefined || lat === undefined) return;
      pickRef.current({ lng, lat, name: lake.name, lake });
    };
    const enter = () => (map.getCanvas().style.cursor = "pointer");
    const leave = () => (map.getCanvas().style.cursor = "");
    sync();
    map.on("style.load", sync);
    map.on("click", LAYER_ID, click);
    map.on("mouseenter", LAYER_ID, enter);
    map.on("mouseleave", LAYER_ID, leave);
    if (frame && !framed.current) {
      framed.current = true;
      const xs = features.map((f) => f.geometry.coordinates[0] ?? 0);
      const ys = features.map((f) => f.geometry.coordinates[1] ?? 0);
      map.fitBounds(
        [
          [Math.min(...xs), Math.min(...ys)],
          [Math.max(...xs), Math.max(...ys)],
        ],
        { padding: 80, maxZoom: 6, duration: 0 },
      );
    }
    return () => {
      map.off("style.load", sync);
      map.off("click", LAYER_ID, click);
      map.off("mouseenter", LAYER_ID, enter);
      map.off("mouseleave", LAYER_ID, leave);
    };
    // `key` stands for the features; the map and framing flag are the other inputs.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [map, key, frame]);

  return features.length;
}
