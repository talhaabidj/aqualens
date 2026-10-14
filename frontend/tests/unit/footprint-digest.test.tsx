import { describe, expect, it } from "vitest";
import { render, screen } from "@testing-library/react";

import { FootprintDigestSection } from "@/components/verified/footprint-digest";
import type { FootprintDigest } from "@/lib/api-types";

const DIGEST: FootprintDigest = {
  assessments: 1240,
  total_co2e_g: 1520.4,
  total_energy_wh: 5600,
  total_water_ml: 5900,
  window: 3,
  median_co2e_g: 0.355,
  p10_co2e_g: 0.31,
  p90_co2e_g: 0.8,
  median_energy_wh: 1.26,
  median_water_ml: 1.34,
  median_llm_tokens: 13054,
  llm_share: 0.97,
  region: "us-west1",
  grid_g_per_kwh: 98,
  method: "ISO/IEC 21031:2024 SCI",
  method_version: "1.0.0",
  recent: [
    { at: "2026-10-12T10:00:00Z", co2e_g: 0.8, llm_calls: 12, llm_tokens: 63057 },
    { at: "2026-10-13T10:00:00Z", co2e_g: 0.36, llm_calls: 5, llm_tokens: 13054 },
    { at: "2026-10-14T10:00:00Z", co2e_g: 0.35, llm_calls: 5, llm_tokens: null },
  ],
};

describe("FootprintDigestSection", () => {
  it("shows typical cost, spread and service totals in readable units", () => {
    render(<FootprintDigestSection digest={DIGEST} />);
    expect(screen.getByRole("heading", { name: /costs the planet/ })).toBeInTheDocument();
    expect(screen.getByText(/0\.31 g–0\.80 g across assessments/)).toBeInTheDocument();
    expect(screen.getByText(/13,054 tokens per assessment/)).toBeInTheDocument();
    expect(screen.getByText(/All 1,240 assessments so far: 1\.52 kg/)).toBeInTheDocument();
    expect(screen.getByText(/5\.90 L water/)).toBeInTheDocument();
  });

  it("describes the per-assessment series for screen readers", () => {
    render(<FootprintDigestSection digest={DIGEST} />);
    expect(
      screen.getByRole("img", {
        name: /last 3 assessments, oldest first: from 0\.80 g .* to 0\.35 g/,
      }),
    ).toBeInTheDocument();
    expect(screen.getByTitle(/12 Gemini calls, 63,057 tokens/)).toBeInTheDocument();
    expect(screen.getByTitle(/5 Gemini calls$/)).toBeInTheDocument();
  });

  it("omits the series when there is only one receipt", () => {
    render(<FootprintDigestSection digest={{ ...DIGEST, recent: DIGEST.recent.slice(0, 1) }} />);
    expect(screen.queryByRole("img")).not.toBeInTheDocument();
  });
});
