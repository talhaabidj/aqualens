"use client";

import { LocateFixed } from "lucide-react";
import Link from "next/link";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import type { MonitoringSessionListItem, WaterBody } from "@/lib/api-types";
import { formatRelative } from "@/lib/format";

type Row = { body: WaterBody; latest: MonitoringSessionListItem | null };

const EARTH_KM = 6371.0088;

/** Great-circle distance in km (haversine). */
export function distanceKm(lat1: number, lon1: number, lat2: number, lon2: number): number {
  const rad = Math.PI / 180;
  const dLat = (lat2 - lat1) * rad;
  const dLon = (lon2 - lon1) * rad;
  const a =
    Math.sin(dLat / 2) ** 2 + Math.cos(lat1 * rad) * Math.cos(lat2 * rad) * Math.sin(dLon / 2) ** 2;
  return 2 * EARTH_KM * Math.asin(Math.min(1, Math.sqrt(a)));
}

/** The water bodies closest to a point, nearest first (those without a centroid are skipped). */
export function nearest(rows: Row[], lat: number, lon: number, count = 5) {
  return rows
    .filter((r) => r.body.centroid)
    .map((r) => {
      const [bodyLon, bodyLat] = r.body.centroid!.coordinates;
      return { ...r, km: distanceKm(lat, lon, bodyLat, bodyLon) };
    })
    .sort((a, b) => a.km - b.km)
    .slice(0, count);
}

function km(value: number): string {
  return value < 10 ? `${value.toFixed(1)} km` : `${Math.round(value).toLocaleString("en")} km`;
}

/**
 * "Water near me": the monitored water bodies closest to where the person is, with their latest
 * status. The position is used in the browser only and never sent anywhere.
 */
export function NearMe({ rows }: { rows: Row[] }) {
  const [state, setState] = useState<
    | { kind: "idle" }
    | { kind: "locating" }
    | { kind: "denied"; message: string }
    | { kind: "found"; lat: number; lon: number }
  >({ kind: "idle" });

  const locate = () => {
    if (!("geolocation" in navigator)) {
      setState({ kind: "denied", message: "This browser cannot share a location." });
      return;
    }
    setState({ kind: "locating" });
    navigator.geolocation.getCurrentPosition(
      (pos) => setState({ kind: "found", lat: pos.coords.latitude, lon: pos.coords.longitude }),
      () => setState({ kind: "denied", message: "Location was not shared, so nothing is listed." }),
      { maximumAge: 600_000, timeout: 15_000 },
    );
  };

  const close = state.kind === "found" ? nearest(rows, state.lat, state.lon) : [];

  return (
    <Card>
      <CardHeader className="flex flex-row flex-wrap items-center justify-between gap-3">
        <CardTitle>Water near me</CardTitle>
        <Button size="sm" variant="outline" onClick={locate} disabled={state.kind === "locating"}>
          <LocateFixed className="size-3.5" aria-hidden />
          {state.kind === "locating" ? "Locating…" : "Use my location"}
        </Button>
      </CardHeader>
      <CardContent>
        {state.kind === "idle" || state.kind === "locating" ? (
          <p className="text-sm text-muted-foreground">
            The water bodies closest to you, with their latest satellite look. Your position stays
            in this browser.
          </p>
        ) : state.kind === "denied" ? (
          <p role="status" className="text-sm text-muted-foreground">
            {state.message}
          </p>
        ) : close.length === 0 ? (
          <p role="status" className="text-sm text-muted-foreground">
            No monitored water body yet. Assess one to see it here.
          </p>
        ) : (
          <ol className="divide-y divide-border" aria-label="Nearest water bodies">
            {close.map(({ body, latest, km: distance }) => (
              <li key={body.id} className="flex items-center justify-between gap-3 py-2 text-sm">
                <Link href={`/water-bodies/${body.id}`} className="min-w-0 hover:underline">
                  <span className="font-medium">{body.name}</span>
                  <span className="block text-xs text-muted-foreground">
                    {latest?.scene_capture_date
                      ? `Satellite look ${formatRelative(latest.scene_capture_date)}`
                      : "Not assessed yet"}
                  </span>
                </Link>
                <span className="shrink-0 text-right">
                  <span className="block font-mono text-xs tabular-nums">{km(distance)}</span>
                  <span className="block text-xs text-muted-foreground capitalize">
                    {latest?.confidence === "insufficient"
                      ? "no clear view"
                      : (latest?.risk_level ?? "—")}
                  </span>
                </span>
              </li>
            ))}
          </ol>
        )}
      </CardContent>
    </Card>
  );
}
