import { describe, expect, it } from "vitest";
import { render, screen } from "@testing-library/react";

import MethodologyPage from "@/app/(marketing)/methodology/page";
import { RiskCard, summaryQuotesLimitations } from "@/components/session/risk-card";
import type { CitizenSummary, RiskAssessment } from "@/lib/api-types";
import { INDEX_FACTS, readableFormula } from "@/lib/science";

describe("published science", () => {
  it("reads formulas the way people write them", () => {
    expect(readableFormula("(red_edge - red) / (red_edge + red)")).toBe(
      "(Red edge − Red) / (Red edge + Red)",
    );
  });

  it("puts the formulas the code computes on the methodology page, not the v1.0 ones", () => {
    const { container } = render(<MethodologyPage />);
    const text = container.textContent ?? "";
    for (const fact of INDEX_FACTS) expect(text).toContain(readableFormula(fact.expr));
    expect(text).toContain("(Green − NIR) / (Green + NIR)");
    expect(text).not.toContain("(NIR − SWIR) / (NIR + SWIR)");
    expect(text).not.toMatch(/masked.mean|water-signal floor/i);
    expect(screen.getByText(/12 µg\/L \(alert level/)).toBeInTheDocument();
    expect(text).toContain("50 scored water pixels (0.5 ha)");
    expect(text).toContain("B02, B03, B04, B05, B08 and B11");
    expect(text).toContain("48 µg/L the top of the scale");
    expect(text).toMatch(/5 or more\s+dead fish or 3 or more complaints/);
  });
});

describe("limitations on the report", () => {
  const risk = {
    level: "low",
    score: 0.22,
    urgency: "routine",
    recommendation: "Routine monitoring.",
    reasoning: "Low chlorophyll.",
    limitations: "Thin cloud near the inlet.",
  } as RiskAssessment;
  const quoting = {
    what_we_could_not_check:
      "Satellites can't see bacteria. Model notes: Thin cloud near the inlet.",
  } as CitizenSummary;

  it("are left out of the score card when the summary on the page quotes them", () => {
    expect(summaryQuotesLimitations(risk, quoting)).toBe(true);
    expect(
      summaryQuotesLimitations(risk, {
        what_we_could_not_check: "Its own words.",
      } as CitizenSummary),
    ).toBe(false);
    expect(summaryQuotesLimitations(risk, null)).toBe(false);
    const { rerender } = render(<RiskCard risk={risk} hideLimitations />);
    expect(screen.queryByText("Thin cloud near the inlet.")).toBeNull();
    rerender(<RiskCard risk={risk} />);
    expect(screen.getByText("Thin cloud near the inlet.")).toBeInTheDocument();
  });
});
