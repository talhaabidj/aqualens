import { describe, expect, it } from "vitest";
import { render, screen } from "@testing-library/react";

import { TrendBars, trendSentence } from "@/components/water-body/satellite-trend";
import type { SatelliteTrend } from "@/lib/api-types";

const TREND: SatelliteTrend = {
  months: [
    {
      month: "2026-06-01",
      look: {
        month: "2026-06-01",
        scene_date: "2026-06-08",
        scene_id: "a",
        score: 79,
        level: "high",
        chla_ug_l: 32.9,
        confidence: "high",
      },
    },
    { month: "2026-07-01", look: null },
    {
      month: "2026-08-01",
      look: {
        month: "2026-08-01",
        scene_date: "2026-08-27",
        scene_id: "b",
        score: 20,
        level: "low",
        chla_ug_l: 9.1,
        confidence: "medium",
      },
    },
  ],
  summary: {
    months_seen: 2,
    months: 3,
    persistence: 0.5,
    peak_month: "2026-06-01",
    slope_per_year: null,
    direction: null,
    direction_note: "A trend needs the same month in two different years (13-24 months of looks).",
  },
  method: "Sentinel-2 L2A",
};

describe("satellite trend", () => {
  it("summarises persistence and the peak month in plain words", () => {
    expect(trendSentence(TREND.summary)).toBe(
      "In 1 of the 2 months seen, the satellite read algae at the WHO's first alert level or above, where Medium starts. Highest in June 2026.",
    );
    expect(trendSentence({ ...TREND.summary, months_seen: 0 })).toMatch(/No clear satellite view/);
  });

  it("states a year-on-year direction only when there is one", () => {
    const rising = {
      ...TREND.summary,
      direction: "rising" as const,
      slope_per_year: 12,
      direction_note: null,
    };
    expect(trendSentence(rising)).toMatch(/Rising by about 12 points a year/);
  });

  it("draws gaps for months with no clear view, never a made-up bar", () => {
    render(<TrendBars trend={TREND} />);
    expect(screen.getByText("July 2026: no clear view")).toBeInTheDocument();
    expect(screen.getByText("June 2026: score 79, high")).toBeInTheDocument();
    expect(screen.getByText(/same month in two different years/)).toBeInTheDocument();
  });

  it("names the level each bar colour is, as a reading against the WHO levels", () => {
    render(<TrendBars trend={TREND} />);
    expect(screen.getByText(/Low: no sign of WHO alert/)).toBeInTheDocument();
    expect(screen.getByText(/Medium: reads like WHO/)).toBeInTheDocument();
    expect(screen.getByText(/High: reads like WHO alert level 2/)).toBeInTheDocument();
  });
});
