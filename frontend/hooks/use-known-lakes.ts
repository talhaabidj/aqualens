"use client";

/**
 * The water bodies already on this service, as dots on the New assessment map. A visitor can tap
 * one instead of finding a lake at country zoom (QA doc 28), and the same lake is then assessed
 * again rather than added twice (the API joins a matching outline to its water body).
 */
import { useEffect, useRef } from "react";
import type { GeoJSONSource, Map as MapLibreMap, MapLayerMouseEvent } from "maplibre-gl";
import { useQuery } from "@tanstack/react-query";

import { api } from "@/lib/api-client";
import { queryKeys } from "@/lib/query-keys";

const SOURCE_ID = "known-lakes";
const LAYER_ID = "known-lakes-dots";

export type KnownLakePick = { lng: number; lat: number; name: string };

export function useKnownLakes(
  map: MapLibreMap | null,
  onPick: (pick: KnownLakePick) => void,
  /** Frame the dots once on arrival, unless the map already starts somewhere chosen. */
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

  const features = (lakes.data ?? [])
    .filter((wb) => wb.centroid?.coordinates?.length === 2)
    .map((wb) => ({
      type: "Feature" as const,
      geometry: wb.centroid!,
      properties: { name: wb.name },
    }));
  const key = features.map((f) => f.properties.name + f.geometry.coordinates.join()).join("|");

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
      const f = e.features?.[0];
      if (!f || f.geometry.type !== "Point") return;
      const [lng = 0, lat = 0] = f.geometry.coordinates;
      const name = String(f.properties?.name ?? "");
      // After the map's own click handler, which clears the suggested name for a bare tap.
      window.setTimeout(() => pickRef.current({ lng, lat, name }), 0);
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
