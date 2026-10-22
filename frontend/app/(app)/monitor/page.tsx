"use client";

import dynamic from "next/dynamic";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import type { GeoJSONSource, Map as MapLibreMap, Marker } from "maplibre-gl";

import { AoiStatusCard, type AoiMode } from "@/components/map/aoi-status-card";
import { BasemapSwitcher } from "@/components/map/basemap-switcher";
import type { Basemap } from "@/components/map/map";
import type { MapSearchPick } from "@/components/map/map-search";
import { NewSessionWizard } from "@/components/session/new-session-wizard";
import { useBrowserPosition } from "@/hooks/use-browser-position";
import { hitsKnownLake, useKnownLakes, type KnownLakePick } from "@/hooks/use-known-lakes";
import { useWaterSnap } from "@/hooks/use-water-snap";
import type { GeoJSONPolygon, SurfaceWaterSnap, WaterBody } from "@/lib/api-types";
import { polygonAreaKm2 } from "@/lib/geo";
import { formatLocationLabel } from "@/lib/location";
import { pointToBufferPolygon } from "@/lib/point";

const Map = dynamic(() => import("@/components/map/map").then((m) => m.Map), {
  ssr: false,
  loading: () => <div className="h-full w-full animate-pulse rounded-md bg-surface-2" />,
});

const AOI_SOURCE_ID = "aoi-preview";
const AOI_FILL_LAYER_ID = "aoi-preview-fill";
const AOI_LINE_LAYER_ID = "aoi-preview-line";
const POINT_BUFFER_KM = 1; // Half-side of the fallback square AOI around a clicked point.

const PIN_SVG = `
<svg viewBox="0 0 30 38" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">
  <defs>
    <linearGradient id="aqualens-pin-grad" x1="15" y1="0" x2="15" y2="38" gradientUnits="userSpaceOnUse">
      <stop offset="0%" stop-color="#3b82f6" />
      <stop offset="55%" stop-color="#06b6d4" />
      <stop offset="100%" stop-color="#0f766e" />
    </linearGradient>
  </defs>
  <path
    d="M15 1 C 22.18 1 28 6.82 28 14 C 28 22 18 33 15 37 C 12 33 2 22 2 14 C 2 6.82 7.82 1 15 1 Z"
    fill="url(#aqualens-pin-grad)"
    stroke="white"
    stroke-width="1.4"
  />
  <circle class="pin-core" cx="15" cy="14" r="4" fill="white" />
</svg>
`;

function createPinElement(): HTMLDivElement {
  // Outer element is what MapLibre transforms each frame; inner element
  // owns the drop-in animation. See `.aqualens-pin` rules in globals.css.
  const outer = document.createElement("div");
  outer.className = "aqualens-pin";
  const inner = document.createElement("div");
  inner.className = "aqualens-pin__inner";
  inner.innerHTML = PIN_SVG;
  outer.appendChild(inner);
  return outer;
}

export default function MonitorPage() {
  const [map, setMap] = useState<MapLibreMap | null>(null);
  const [point, setPoint] = useState<{ lng: number; lat: number } | null>(null);
  const [basemap, setBasemap] = useState<Basemap>("street");
  const [suggestedName, setSuggestedName] = useState<string | null>(null);
  const [aoiMode, setAoiMode] = useState<AoiMode>("lake");
  // A lake already on AquaLens, picked from its dot: its saved outline is used as it is.
  const [known, setKnown] = useState<WaterBody | null>(null);
  const snap = useWaterSnap(known ? null : point);
  // A visitor who already allows location for this site starts near home, not on the Alps. Never
  // a prompt on arrival: the hook only reads a position the browser already grants.
  const { position } = useBrowserPosition();
  const nearHome = position.kind === "found" ? position : null;
  const startedNearHome = useRef(false);
  useEffect(() => {
    // Once, on arrival: after that (or once a point is picked) the map stays where it is put.
    if (!map || !nearHome || point || startedNearHome.current) return;
    startedNearHome.current = true;
    map.jumpTo({ center: [nearHome.lon, nearHome.lat], zoom: 8 });
  }, [map, nearHome, point]);

  const markerRef = useRef<Marker | null>(null);

  // The AOI is the traced lake outline when the tap lands on (or within 1 km of) mapped
  // surface water, else a square around the pin. Either way the wizard and the
  // backend work in terms of a polygon.
  const square = useMemo<GeoJSONPolygon | null>(
    () => (point ? pointToBufferPolygon(point.lng, point.lat, POINT_BUFFER_KM) : null),
    [point],
  );
  const knownOutline = useMemo<SurfaceWaterSnap | null>(
    () =>
      known
        ? {
            geometry: known.geometry,
            area_km2: known.area_km2 ?? polygonAreaKm2(known.geometry),
            permanent_fraction: null,
            distance_m: 0,
            clipped: false,
            eroded: false,
            threshold: null,
            source_items: [],
            attribution: "",
            name: known.name,
          }
        : null,
    [known],
  );
  const lake = knownOutline ?? snap.data ?? null;
  const usingLake = aoiMode === "lake" && lake !== null;
  const polygon = usingLake ? lake.geometry : square;
  const area = useMemo(
    () => (usingLake ? lake.area_km2 : square ? polygonAreaKm2(square) : 0),
    [usingLake, lake, square],
  );
  const locationLabel = useMemo(
    () =>
      point
        ? formatLocationLabel({
            name: suggestedName,
            lng: point.lng,
            lat: point.lat,
            digits: 3,
          })
        : null,
    [point, suggestedName],
  );

  // Keep a faint preview polygon in sync with the latest clicked point.
  useEffect(() => {
    if (!map) return;
    const feature = polygon
      ? { type: "Feature" as const, geometry: polygon, properties: {} }
      : null;
    const empty = { type: "FeatureCollection" as const, features: [] };

    const syncAoiPreview = () => {
      let source: GeoJSONSource | undefined;
      try {
        source = map.getSource(AOI_SOURCE_ID) as GeoJSONSource | undefined;
      } catch {
        // Map style is temporarily unavailable (style swap / HMR teardown).
        return;
      }

      if (!source) {
        if (!feature) return;
        map.addSource(AOI_SOURCE_ID, { type: "geojson", data: feature });
        if (!map.getLayer(AOI_FILL_LAYER_ID)) {
          map.addLayer({
            id: AOI_FILL_LAYER_ID,
            type: "fill",
            source: AOI_SOURCE_ID,
            paint: { "fill-color": "#06b6d4", "fill-opacity": 0.14 },
          });
        }
        if (!map.getLayer(AOI_LINE_LAYER_ID)) {
          map.addLayer({
            id: AOI_LINE_LAYER_ID,
            type: "line",
            source: AOI_SOURCE_ID,
            paint: { "line-color": "#06b6d4", "line-width": 1.6 },
          });
        }
        return;
      }

      source.setData(feature ?? empty);
    };

    syncAoiPreview();
    map.on("style.load", syncAoiPreview);
    return () => {
      map.off("style.load", syncAoiPreview);
    };
  }, [map, polygon]);

  // Frame a freshly traced outline so the whole lake is visible (once per traced point).
  const framedRef = useRef<string | null>(null);
  useEffect(() => {
    if (!map || !point || !lake || aoiMode !== "lake") return;
    const key = `${point.lng.toFixed(4)},${point.lat.toFixed(4)}`;
    if (framedRef.current === key) return;
    framedRef.current = key;
    const ring = lake.geometry.coordinates[0] ?? [];
    let minX = Infinity,
      minY = Infinity,
      maxX = -Infinity,
      maxY = -Infinity;
    for (const [x = 0, y = 0] of ring) {
      minX = Math.min(minX, x);
      minY = Math.min(minY, y);
      maxX = Math.max(maxX, x);
      maxY = Math.max(maxY, y);
    }
    map.fitBounds(
      [
        [minX, minY],
        [maxX, maxY],
      ],
      { padding: 96, maxZoom: 14, duration: 600 },
    );
  }, [map, point, lake, aoiMode]);

  // Replace the dropped pin whenever the selected point changes.
  useEffect(() => {
    if (!map) return;
    markerRef.current?.remove();
    markerRef.current = null;
    if (!point) return;
    let cancelled = false;
    (async () => {
      const { Marker: MarkerCtor } = await import("maplibre-gl");
      if (cancelled || !map) return;
      markerRef.current = new MarkerCtor({ element: createPinElement(), anchor: "bottom" })
        .setLngLat([point.lng, point.lat])
        .addTo(map);
    })();
    return () => {
      cancelled = true;
    };
  }, [map, point]);

  useEffect(() => {
    return () => {
      markerRef.current?.remove();
      markerRef.current = null;
    };
  }, []);

  // The lakes already on the service, as dots to tap: their name comes with them.
  const pickKnownLake = useCallback((pick: KnownLakePick) => {
    setKnown(pick.lake);
    setPoint({ lng: pick.lng, lat: pick.lat });
    setSuggestedName(pick.name || null);
    setAoiMode("lake");
  }, []);
  const knownLakes = useKnownLakes(map, pickKnownLake, !nearHome && !point);

  const handleMapClick = useCallback(
    (lngLat: { lng: number; lat: number }) => {
      // A tap on a known-lake dot is that lake; its own handler picks it.
      if (map && hitsKnownLake(map, lngLat)) return;
      setKnown(null);
      setPoint(lngLat);
      setSuggestedName(null);
      setAoiMode("lake");
      // Recentre on the click so the pin is always visibly inside the viewport,
      // even if the user clicked near the edge.
      map?.easeTo({ center: [lngLat.lng, lngLat.lat], duration: 350 });
    },
    [map],
  );

  const handleSearchPick = useCallback(
    (pick: MapSearchPick) => {
      setKnown(null);
      setPoint({ lng: pick.lng, lat: pick.lat });
      setSuggestedName(pick.source === "place" ? pick.name : null);
      setAoiMode("lake");
      map?.flyTo({
        center: [pick.lng, pick.lat],
        zoom: pick.source === "coords" ? 12 : 11,
        duration: 800,
        essential: true,
      });
    },
    [map],
  );

  // What a screen reader hears after each pick. A known lake's outline is saved, so its snap query
  // is off (and reads as pending): it is checked before the tracing states (Duo on MR 144).
  const squareWords = `${POINT_BUFFER_KM * 2} kilometre square at ${locationLabel}`;
  const announcement = !point
    ? "Click the map to pick a target."
    : known
      ? usingLake
        ? `Picked ${known.name}, with the outline it was checked with before. Continue in the panel to start the assessment.`
        : `Using a ${squareWords}. Continue in the panel to start the assessment.`
      : snap.isPending
        ? `Point selected at ${locationLabel}. Looking for the water body.`
        : usingLake
          ? `Traced the lake outline at ${locationLabel}. Continue in the panel to start the assessment.`
          : `Using a ${squareWords}. Continue in the panel to start the assessment.`;

  return (
    <div className="flex flex-col lg:grid lg:h-screen lg:min-h-[640px] lg:grid-cols-[1fr_400px]">
      {/* Phones: a map at the top half of the screen and the form flowing under it, with the
          wizard's Continue bar pinned above the tab bar. Desktop: map and rail side by side. */}
      <div className="relative h-[46svh] min-h-[300px] overflow-hidden border-b border-border lg:h-auto lg:min-h-0 lg:border-r lg:border-b-0">
        <Map
          basemap={basemap}
          onReady={setMap}
          onMapClick={handleMapClick}
          interactive
          initialCenter={[10.0, 45.5]}
          initialZoom={5}
        />

        {/* Top-left: what the AOI is (traced lake or square) and a switch between them.
            Search lives in the right rail so the map area stays uncluttered. */}
        <AoiStatusCard
          locationLabel={locationLabel}
          bufferKm={POINT_BUFFER_KM}
          mode={aoiMode}
          onModeChange={setAoiMode}
          snap={known ? knownOutline : snap.data}
          snapStatus={
            known
              ? "success"
              : point
                ? snap.isPending
                  ? "pending"
                  : snap.isError
                    ? "error"
                    : "success"
                : "idle"
          }
          savedOutline={known !== null}
          areaKm2={area}
          knownLakes={knownLakes}
        />

        {/* Bottom-left basemap switcher. The chip stays anchored here and
            expands vertically when opened. On phones the map credit spans the
            bottom edge, so the chip sits above it. */}
        <div className="absolute bottom-12 left-4 z-10 sm:bottom-6">
          <BasemapSwitcher value={basemap} onChange={setBasemap} />
        </div>

        <p className="sr-only" aria-live="polite">
          {announcement}
        </p>
      </div>
      <aside className="flex flex-col bg-surface-1 lg:h-full lg:min-h-0">
        <NewSessionWizard
          polygon={polygon}
          areaKm2={polygon ? area : undefined}
          polygonSource={
            usingLake
              ? known
                ? (known.source ?? "user_drawn")
                : lake.source === "osm"
                  ? "osm_snap"
                  : "jrc_gsw_snap"
              : "user_drawn"
          }
          // A searched place's name first, else the traced lake's OpenStreetMap name.
          suggestedName={suggestedName ?? (usingLake ? (lake.name ?? null) : null)}
          onSearchPick={handleSearchPick}
        />
      </aside>
    </div>
  );
}
