import { afterEach, describe, expect, it, vi } from "vitest";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";

import { LiveLakes, nearestBodies, nearestLooks } from "@/components/marketing/live-lakes";
import { api } from "@/lib/api-client";
import type { MonitoringSessionListItem, WaterBody } from "@/lib/api-types";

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

const look = (id: string, bodyId: string, name: string) =>
  ({
    id,
    water_body_id: bodyId,
    water_body_name: name,
    status: "complete",
    risk_level: "medium",
    risk_score: 0.5,
    confidence: "high",
    scene_capture_date: "2026-10-12T05:40:00Z",
    scene_image: { url: "x", bbox: [0, 0, 1, 1], width: 720, height: 480 },
  }) as unknown as MonitoringSessionListItem;

const BODIES = [
  body("rawal", "Rawal Lake", 73.12, 33.7),
  body("simly", "Simly Dam", 73.36, 33.72),
  body("geneva", "Lake Geneva", 6.5, 46.4),
  body("none", "No outline", 0, null),
];
const SESSIONS: Record<string, MonitoringSessionListItem[]> = {
  rawal: [look("s-rawal", "rawal", "Rawal Lake")],
  simly: [], // assessed, but no scored look yet
  geneva: [look("s-geneva", "geneva", "Lake Geneva")],
};

describe("nearest lakes", () => {
  it("orders water bodies by distance and keeps only those with a scored look", () => {
    const near = nearestBodies(BODIES, 33.69, 73.05, 8);
    expect(near.map((n) => n.body.id)).toEqual(["rawal", "simly", "geneva"]);
    const looks = nearestLooks(near, (id) => SESSIONS[id], 4);
    expect(looks.map((l) => l.id)).toEqual(["s-rawal", "s-geneva"]);
    expect(looks[0]!.km).toBeLessThan(10);
    expect(nearestLooks(near, (id) => SESSIONS[id], 1)).toHaveLength(1);
  });
});

describe("LiveLakes", () => {
  afterEach(() => vi.restoreAllMocks());

  function renderWith(permission: PermissionState, fail?: number) {
    vi.spyOn(api, "listSessions").mockImplementation(async (params) =>
      params?.water_body_id
        ? (SESSIONS[params.water_body_id] ?? [])
        : [look("s-geneva", "geneva", "Lake Geneva")],
    );
    vi.spyOn(api, "listWaterBodies").mockResolvedValue(BODIES);
    const getCurrentPosition = vi.fn((ok: PositionCallback, err?: PositionErrorCallback | null) =>
      fail
        ? err?.({ code: fail, PERMISSION_DENIED: 1, TIMEOUT: 3 } as GeolocationPositionError)
        : ok({ coords: { latitude: 33.69, longitude: 73.05 } } as GeolocationPosition),
    );
    Object.defineProperty(navigator, "geolocation", {
      configurable: true,
      value: { getCurrentPosition },
    });
    Object.defineProperty(navigator, "permissions", {
      configurable: true,
      value: { query: vi.fn().mockResolvedValue({ state: permission }) },
    });
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={client}>
        <LiveLakes />
      </QueryClientProvider>,
    );
    return getCurrentPosition;
  }

  it("never asks for a position on its own; a click asks, then shows the nearest lakes", async () => {
    const ask = renderWith("prompt");
    expect(await screen.findByText("Lake Geneva")).toBeInTheDocument();
    expect(ask).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: /show water near me/i }));
    expect(await screen.findByText("Rawal Lake")).toBeInTheDocument();
    expect(ask).toHaveBeenCalledOnce();
    expect(screen.getAllByText(/km away/)).toHaveLength(2); // Rawal Lake, then Lake Geneva
    expect(screen.getByText(/nearest to you/i)).toHaveTextContent(/stays in this browser/);
  });

  it("reads the position at once when this site is already allowed", async () => {
    const ask = renderWith("granted");
    await waitFor(() => expect(ask).toHaveBeenCalledOnce());
    expect(await screen.findByText("Rawal Lake")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /show water near me/i })).not.toBeInTheDocument();
  });

  it("says so when the visitor has blocked location, and shows the newest lakes", async () => {
    const ask = renderWith("denied");
    expect(await screen.findByText(/location not shared/i)).toBeInTheDocument();
    expect(ask).not.toHaveBeenCalled();
    expect(screen.getByText("Lake Geneva")).toBeInTheDocument();
  });

  it("lets the visitor try again after a timeout or a dismissed prompt", async () => {
    renderWith("prompt", 3); // TIMEOUT
    fireEvent.click(await screen.findByRole("button", { name: /show water near me/i }));
    expect(await screen.findByText(/could not be read/i)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /try again/i })).toBeInTheDocument();
    expect(screen.queryByText(/location not shared/i)).not.toBeInTheDocument();
  });

  it("treats a dismissed prompt as try-again, not as blocked", async () => {
    renderWith("prompt", 1); // PERMISSION_DENIED, while the permission is still "prompt"
    fireEvent.click(await screen.findByRole("button", { name: /show water near me/i }));
    expect(await screen.findByRole("button", { name: /try again/i })).toBeInTheDocument();
  });
});
