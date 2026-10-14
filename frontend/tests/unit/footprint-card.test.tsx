import { describe, expect, it } from "vitest";
import { render, screen } from "@testing-library/react";

import { FootprintCard, ledDuration } from "@/components/session/footprint-card";
import type { Footprint } from "@/lib/api-types";

const FOOTPRINT: Footprint = {
  co2e_g: { median: 0.666, p5: 0.153, p95: 3.128 },
  energy_wh: { median: 2.43, p5: 0.6, p95: 10.5 },
  water_ml: { median: 2.62, p5: 0.7, p95: 9.8 },
  compute_co2e_g: 0.0021,
  llm_co2e_g: 0.653,
  embodied_co2e_g: 0.011,
  llm_calls: 10,
  llm_tokens: 44200,
  cpu_seconds: 6,
  wall_seconds: 57,
  region: "us-west1",
  grid_g_per_kwh: 98,
  method: "ISO/IEC 21031:2024 SCI",
  method_version: "1.0.0",
  sources: ["Google 2025 (arXiv 2508.15734), 0.24 Wh median prompt"],
};

describe("FootprintCard", () => {
  it("shows carbon with its interval, water, energy and a plain comparison", () => {
    render(<FootprintCard footprint={FOOTPRINT} />);
    expect(screen.getByText(/0\.67 g/)).toBeInTheDocument();
    expect(screen.getByText(/90 % range 0\.15 g–3\.13 g/)).toBeInTheDocument();
    expect(screen.getByText("2.62 mL")).toBeInTheDocument();
    expect(screen.getByText(/10 W LED bulb for 15 minutes/)).toBeInTheDocument();
    expect(screen.getByText(/10 Gemini calls, 44,200 tokens/)).toBeInTheDocument();
  });

  it("describes the breakdown for screen readers", () => {
    render(<FootprintCard footprint={FOOTPRINT} />);
    expect(screen.getByRole("img", { name: /Gemini 98%/ })).toBeInTheDocument();
  });

  it("does not invent token counts", () => {
    render(<FootprintCard footprint={{ ...FOOTPRINT, llm_calls: 1, llm_tokens: null }} />);
    expect(screen.getByText(/1 Gemini call;/)).toBeInTheDocument();
  });
});

describe("ledDuration", () => {
  it("uses seconds for tiny amounts and pluralises correctly", () => {
    expect(ledDuration(0.022)).toBe("8 seconds");
    expect(ledDuration(0.002)).toBe("1 second");
    expect(ledDuration(0.25)).toBe("2 minutes");
    expect(ledDuration(2.43)).toBe("15 minutes");
  });
});

describe("FootprintCard reuse note", () => {
  it("says no model was called and links to the assessment it reused", () => {
    render(
      <FootprintCard
        footprint={{ ...FOOTPRINT, llm_calls: 0, llm_tokens: 0, llm_co2e_g: 0 }}
        reusedFrom="2f29968f-0000-4000-8000-000000000000"
      />,
    );
    expect(screen.getByText(/No Gemini call/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "See that assessment" })).toHaveAttribute(
      "href",
      "/sessions/2f29968f-0000-4000-8000-000000000000",
    );
  });

  it("shows no note for a fresh explanation", () => {
    render(<FootprintCard footprint={FOOTPRINT} />);
    expect(screen.queryByText(/No Gemini call/)).not.toBeInTheDocument();
  });
});
