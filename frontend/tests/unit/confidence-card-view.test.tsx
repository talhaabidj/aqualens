import { describe, expect, it } from "vitest";
import { render, screen } from "@testing-library/react";

import { ConfidenceCard } from "@/components/session/confidence-card";
import type { Confidence } from "@/lib/api-types";

const quality: Confidence = {
  level: "high",
  reasons: [],
  water_pixels: 38600,
  scored_pixels: 38500,
  water_fraction: 0.9,
  cloud_fraction: 0,
  swir_water_p50: 0.007,
  hazard_ci: [0.51, 0.52],
  chla_ug_l: 19,
};

describe("ConfidenceCard", () => {
  it("says how close lab tests come instead of a one-point pixel range", () => {
    render(<ConfidenceCard quality={quality} />);
    expect(screen.getByText("Lab-checked accuracy")).toBeInTheDocument();
    expect(screen.getByText(/± 24/)).toBeInTheDocument();
    // Measured on the NOAA match-ups (science.json, tested against the calibration), not assumed.
    expect(screen.getByText(/algae reading on 64% of samples/)).toBeInTheDocument();
    expect(screen.queryByText(/likely range/i)).toBeNull();
    expect(screen.queryByText("51–52")).toBeNull();
  });

  it("gives no accuracy and no level when too little clear water was seen", () => {
    render(<ConfidenceCard quality={{ ...quality, level: "insufficient" }} />);
    expect(screen.queryByText("Lab-checked accuracy")).toBeNull();
    expect(screen.getByText(/no risk level is given/i)).toBeInTheDocument();
  });
});
