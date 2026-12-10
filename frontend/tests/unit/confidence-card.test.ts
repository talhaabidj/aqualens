import { describe, expect, it } from "vitest";

import { LAB_ACCURACY_POINTS, hectares } from "@/components/session/confidence-card";
import { withoutUnscoredLevel } from "@/lib/api-client";
import type { Confidence, MonitoringSessionListItem } from "@/lib/api-types";

const quality: Confidence = {
  level: "high",
  reasons: [],
  water_pixels: 13000,
  scored_pixels: 12500,
  water_fraction: 1,
  cloud_fraction: 0,
  swir_water_p50: 0.007,
  hazard_ci: [0.31, 0.36],
  chla_ug_l: 12.5,
};

describe("confidence card helpers", () => {
  it("states the lab-checked accuracy, not the much narrower pixel spread", () => {
    // 24.2 points RMS against NOAA lab samples (backend/tests/test_public_science.py ties it to
    // the sampling planner); the pixel bootstrap of this look spans only 5 points.
    expect(LAB_ACCURACY_POINTS).toBe(24);
    expect(quality.hazard_ci![1] - quality.hazard_ci![0]).toBeLessThan(0.1);
  });

  it("reports clear water in hectares (100 pixels of 10 m per hectare)", () => {
    expect(hectares(12500)).toBe("125 ha");
    expect(hectares(55)).toBe("0.6 ha");
  });
});

describe("withoutUnscoredLevel", () => {
  const item = {
    risk_level: "high",
    risk_score: 0.8,
    confidence: "insufficient",
  } as MonitoringSessionListItem;

  it("clears level and score when there was too little clear water", () => {
    expect(withoutUnscoredLevel(item)).toMatchObject({ risk_level: null, risk_score: null });
  });

  it("leaves scored assessments alone", () => {
    const scored = { ...item, confidence: "medium" } as MonitoringSessionListItem;
    expect(withoutUnscoredLevel(scored)).toBe(scored);
  });
});
