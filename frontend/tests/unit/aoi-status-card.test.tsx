import { describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen } from "@testing-library/react";

import { AoiStatusCard } from "@/components/map/aoi-status-card";
import type { SurfaceWaterSnap } from "@/lib/api-types";

const SNAP: SurfaceWaterSnap = {
  geometry: {
    type: "Polygon",
    coordinates: [
      [
        [73.11, 33.69],
        [73.14, 33.69],
        [73.14, 33.71],
        [73.11, 33.69],
      ],
    ],
  },
  area_km2: 4.63,
  permanent_fraction: 0.574,
  distance_m: 0,
  clipped: false,
  eroded: true,
  threshold: 50,
  source_items: ["70E_40Nv1_3_2020"],
  attribution: "Water outline: JRC Global Surface Water v1.3",
};

const base = {
  locationLabel: "Rawal Lake (33.700°N · 73.125°E)",
  bufferKm: 1,
  mode: "lake" as const,
  onModeChange: () => {},
  areaKm2: 4.63,
};

describe("AoiStatusCard", () => {
  it("invites a tap before a point is picked", () => {
    render(<AoiStatusCard {...base} locationLabel={null} snap={undefined} snapStatus="idle" />);
    expect(screen.getByText(/draws its outline/i)).toBeInTheDocument();
  });

  it("shows progress while the outline is being traced", () => {
    render(<AoiStatusCard {...base} snap={undefined} snapStatus="pending" />);
    expect(screen.getByText(/finding the water body/i)).toBeInTheDocument();
    expect(screen.queryByRole("radiogroup")).not.toBeInTheDocument();
  });

  it("describes a traced lake and switches to the square", () => {
    const onModeChange = vi.fn();
    render(
      <AoiStatusCard {...base} onModeChange={onModeChange} snap={SNAP} snapStatus="success" />,
    );
    expect(screen.getByText("Lake outline", { selector: "p" })).toBeInTheDocument();
    expect(screen.getByText(/water most of the year/)).toBeInTheDocument();
    expect(
      screen.getByText("Outline: JRC Global Surface Water, set 30 m back from the shore"),
    ).toBeInTheDocument();
    expect(screen.getByRole("radio", { name: /lake outline/i })).toHaveAttribute(
      "aria-checked",
      "true",
    );
    fireEvent.click(screen.getByRole("radio", { name: /2 km square/i }));
    expect(onModeChange).toHaveBeenCalledWith("square");
  });

  it("explains snapping, clipping and seasonal water", () => {
    render(
      <AoiStatusCard
        {...base}
        snap={{ ...SNAP, distance_m: 322.9, clipped: true, permanent_fraction: 0.3 }}
        snapStatus="success"
      />,
    );
    expect(screen.getByText(/nearest shore, 323 m away/)).toBeInTheDocument();
    expect(screen.getByText(/clipped to a square/)).toBeInTheDocument();
    expect(screen.getByText(/mostly seasonal water/i)).toBeInTheDocument();
  });

  it("credits an OpenStreetMap outline and claims no permanence it does not know", () => {
    const osm: SurfaceWaterSnap = {
      ...SNAP,
      permanent_fraction: null,
      threshold: null,
      source: "osm",
      source_items: ["osm:way/123"],
      attribution: "Water outline © OpenStreetMap contributors (ODbL 1.0), via Nominatim",
    };
    render(<AoiStatusCard {...base} snap={osm} snapStatus="success" />);
    expect(screen.getByText(/outline from openstreetmap/i)).toBeInTheDocument();
    expect(
      screen.getByText(/© OpenStreetMap contributors \(ODbL\), set 10 m back from the shore/),
    ).toBeInTheDocument();
    expect(screen.queryByText(/JRC Global Surface Water/)).not.toBeInTheDocument();
    expect(screen.queryByText(/permanent water/)).not.toBeInTheDocument();
    expect(screen.queryByText(/seasonal/)).not.toBeInTheDocument();
  });

  it("falls back to the square when there is no mapped water", () => {
    render(<AoiStatusCard {...base} mode="lake" snap={null} snapStatus="success" areaKm2={3.14} />);
    expect(
      screen.getByText(/no mapped water within 1 km; using a 2 km square/i),
    ).toBeInTheDocument();
    expect(screen.getByText("2 km square", { selector: "p" })).toBeInTheDocument();
    expect(screen.queryByRole("radiogroup")).not.toBeInTheDocument();
  });

  it("names a saved outline as the one the lake was checked with before", () => {
    render(<AoiStatusCard {...base} snap={SNAP} snapStatus="success" savedOutline />);
    expect(
      screen.getByText(/Outline: the one this lake was checked with before/),
    ).toBeInTheDocument();
    expect(screen.queryByText(/JRC Global Surface Water/)).not.toBeInTheDocument();
  });
});
