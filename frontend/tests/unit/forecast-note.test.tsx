import { describe, expect, it } from "vitest";
import { render, screen } from "@testing-library/react";

import { ForecastCheckView, forecastConclusion } from "@/components/verified/lab-truth";
import { forecastText } from "@/components/water-body/forecast-note";
import type { ForecastCheck, WaterBodyForecast } from "@/lib/api-types";

const CHECK: ForecastCheck = {
  pairs: 55,
  stations: 8,
  gap_days_median: 14,
  window_days: [3, 14],
  persistence: { rate: 0.291, ci95: [0.182, 0.418], median_abs_error_ug_l: 8.9 },
  lab_persistence: { rate: 0.491, ci95: [0.364, 0.618], median_abs_error_ug_l: 12.2 },
  nowcast: { rate: 0.618, ci95: [0.491, 0.745], median_abs_error_ug_l: 5.7 },
  persistence_minus_lab: { difference: -0.2, ci95: [-0.364, -0.054] },
};

const FORECAST: WaterBodyForecast = {
  latest: {
    session_id: "s1",
    captured_at: "2026-10-19T10:00:00Z",
    chla_ug_l: 15,
    band: "alert level 1",
  },
  statement:
    "If nothing changes, the next sample is most likely at WHO alert level 1 (about 15 µg/L).",
  check: CHECK,
  own: { pairs: 0, hits: 0, rate: null },
  window_days: [3, 14],
};

describe("forecastText", () => {
  it("passes the API's statement through, and says nothing before a look exists", () => {
    expect(forecastText(FORECAST)).toBe(FORECAST.statement);
    expect(forecastText({ ...FORECAST, latest: null })).toBeNull();
    expect(forecastText(undefined)).toBeNull();
  });
});

describe("ForecastCheckView", () => {
  it("shows the three rates with their intervals and the conclusion", () => {
    render(<ForecastCheckView result={CHECK} label="NOAA" />);
    expect(
      screen.getByText(/55 pairs of consecutive samples at 8 stations, 3 to 14 days apart/),
    ).toBeInTheDocument();
    expect(screen.getByText("29 %")).toBeInTheDocument();
    expect(screen.getByText("49 %")).toBeInTheDocument();
    expect(screen.getByText("62 %")).toBeInTheDocument();
    expect(screen.getByText(/AquaLens does not forecast/)).toBeInTheDocument();
    const { container } = render(<ForecastCheckView result={{ pairs: 0 }} label="X" />);
    expect(container).toBeEmptyDOMElement();
  });

  it("words the conclusion from the paired difference, not from a fixed sentence", () => {
    expect(forecastConclusion(CHECK)).toMatch(
      /worse than carrying the last lab result \(-20 points against the lab's own last result, 95 % CI -36 to -5\)/,
    );
    expect(
      forecastConclusion({
        ...CHECK,
        persistence_minus_lab: { difference: -0.05, ci95: [-0.2, 0.1] },
      }),
    ).toMatch(/not clearly better/);
    expect(
      forecastConclusion({
        ...CHECK,
        persistence_minus_lab: { difference: 0.3, ci95: [0.1, 0.5] },
      }),
    ).toMatch(/beats/);
    expect(forecastConclusion({ ...CHECK, persistence_minus_lab: undefined })).toMatch(
      /not clearly better/,
    );
  });
});
