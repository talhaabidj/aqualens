import { describe, expect, it } from "vitest";
import { render, screen } from "@testing-library/react";

import { DriversView } from "@/components/session/drivers-card";
import type { SessionDrivers } from "@/lib/api-types";

const days = [
  "2026-09-28",
  "2026-09-29",
  "2026-09-30",
  "2026-10-01",
  "2026-10-02",
  "2026-10-03",
  "2026-10-04",
];

const DRIVERS: SessionDrivers = {
  reference_date: "2026-10-04",
  rainfall: {
    end: "2026-10-04",
    daily: days.map((day, i) => ({ day, mm: i === 6 ? null : 0.05 })),
    total_mm: 0.3,
    days_with_data: 6,
    source: "NASA POWER",
  },
  water_temperature: {
    celsius: 26.0,
    celsius_p10: 25.8,
    celsius_p90: 26.2,
    pixels: 3235,
    scene_id: "LC08_L2SP_150037_20261004_02_T1",
    platform: "landsat-8",
    acquired: "2026-10-04",
    days_from_scene: 0,
    source: "Landsat",
  },
  notes: [
    { driver: "rainfall", level: "info", text: "A dry week before the image." },
    { driver: "temperature", level: "watch", text: "Warm water (26 °C)." },
  ],
  unavailable: {},
};

describe("DriversView", () => {
  it("shows rain, temperature and their meaning", () => {
    render(<DriversView drivers={DRIVERS} />);
    expect(screen.getByText("0.3")).toBeInTheDocument();
    expect(screen.getByText(/1 day\(s\) not yet published/)).toBeInTheDocument();
    expect(screen.getByText("26.0")).toBeInTheDocument();
    expect(screen.getByText(/Landsat 8/)).toBeInTheDocument();
    expect(screen.getByText(/same day/)).toBeInTheDocument();
    expect(screen.getByText("Worth watching:")).toBeInTheDocument();
  });

  it("explains a missing source instead of showing zeros", () => {
    render(
      <DriversView
        drivers={{
          ...DRIVERS,
          water_temperature: null,
          notes: [],
          unavailable: { temperature: "no clear Landsat thermal view of enough open water" },
        }}
      />,
    );
    expect(screen.getByText(/no clear Landsat thermal view/)).toBeInTheDocument();
  });
});

describe("DriversView land use", () => {
  it("shows the share of fields or built-up land and the main classes", () => {
    render(
      <DriversView
        drivers={{
          ...DRIVERS,
          land_use: {
            shares: { "tree cover": 0.71, "built-up": 0.15, cropland: 0.1, grassland: 0.04 },
            pressure_share: 0.25,
            land_pixels: 63513,
            ring_m: 1000,
            source: "ESA WorldCover 2021 v200 (10 m), CC BY 4.0",
          },
        }}
      />,
    );
    expect(screen.getByText("Land within 1 km")).toBeInTheDocument();
    expect(screen.getByText(/% fields or built-up/)).toBeInTheDocument();
    expect(screen.getByText("tree cover 71%")).toBeInTheDocument();
    expect(screen.getByText(/CC BY 4.0/)).toBeInTheDocument();
  });

  it("says why when there is no land-cover answer", () => {
    render(
      <DriversView
        drivers={{
          ...DRIVERS,
          land_use: null,
          unavailable: { land_use: "no WorldCover land pixels around this water body" },
        }}
      />,
    );
    expect(screen.getByText(/no WorldCover land pixels/)).toBeInTheDocument();
  });
});
