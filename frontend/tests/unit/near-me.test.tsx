import { describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen, within } from "@testing-library/react";

import { distanceKm, NearMe, nearest } from "@/components/water-body/near-me";
import type { WaterBody } from "@/lib/api-types";

const body = (id: string, name: string, lon: number, lat: number | null): WaterBody => ({
  id,
  name,
  description: null,
  geometry: { type: "Polygon", coordinates: [] },
  centroid: lat === null ? null : { type: "Point", coordinates: [lon, lat] },
  area_km2: 1,
  source: null,
  drinking_water_source: false,
  created_at: "2026-10-01T00:00:00Z",
  updated_at: "2026-10-01T00:00:00Z",
});

const ROWS = [
  { body: body("1", "Simly Dam", 73.36, 33.72), latest: null },
  { body: body("2", "Rawal Lake", 73.12, 33.7), latest: null },
  { body: body("3", "Lake Geneva", 6.5, 46.4), latest: null },
  { body: body("4", "No outline yet", 0, null), latest: null },
];

describe("near me", () => {
  it("measures great-circle distance", () => {
    expect(distanceKm(33.7, 73.12, 33.7, 73.12)).toBe(0);
    expect(distanceKm(0, 0, 0, 1)).toBeCloseTo(111.2, 1);
  });

  it("lists the closest water bodies first and skips those without a position", () => {
    const close = nearest(ROWS, 33.69, 73.05, 3);
    expect(close.map((r) => r.body.name)).toEqual(["Rawal Lake", "Simly Dam", "Lake Geneva"]);
  });

  it("asks for the location only on a click and keeps it in the browser", () => {
    const getCurrentPosition = vi.fn((ok: PositionCallback) =>
      ok({ coords: { latitude: 33.69, longitude: 73.05 } } as GeolocationPosition),
    );
    Object.defineProperty(navigator, "geolocation", {
      value: { getCurrentPosition },
      configurable: true,
    });
    render(<NearMe rows={ROWS} />);
    expect(getCurrentPosition).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: /use my location/i }));
    const list = screen.getByRole("list", { name: /nearest water bodies/i });
    expect(within(list).getAllByRole("listitem")[0]).toHaveTextContent("Rawal Lake");
    expect(within(list).getAllByRole("link")[0]).toHaveAttribute("href", "/water-bodies/2");
  });
});
