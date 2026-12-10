import { describe, expect, it } from "vitest";
import { render, screen } from "@testing-library/react";

import { SamplingPlanView } from "@/components/planner/sampling-plan-card";
import type { SamplingPlan } from "@/lib/api-types";

const PLAN: SamplingPlan = {
  priorities: [
    {
      water_body_id: "a",
      water_body: "Lake Erie, western basin",
      drinking_water_source: false,
      session_id: "s1",
      score: 50,
      level: "medium",
      days_since_look: 40,
      sigma: 21.5,
      p_other_band: 0.443,
      weight: 1,
      priority: 0.443,
      reason:
        "Score 50 is 16 points below the high-risk threshold (66); last satellite look 40 days ago.",
    },
    {
      water_body_id: "b",
      water_body: "Rawal Lake",
      drinking_water_source: true,
      session_id: "s2",
      score: 31,
      level: "low",
      days_since_look: 0,
      sigma: 8,
      p_other_band: 0.401,
      weight: 1,
      priority: 0.401,
      reason: "Score 31 is 2 points below the medium-risk threshold (33); seen by satellite today.",
    },
  ],
  water_bodies_considered: 7,
  assumptions: {
    sigma_default_points: 8,
    drift_points_per_day: 0.5,
    history: 5,
    drinking_water_weight: 2,
    note: "modelled",
  },
};

describe("SamplingPlanView", () => {
  it("shows a look with too little clear water as no clear view, without a level", () => {
    const unscored: SamplingPlan = {
      ...PLAN,
      priorities: [
        {
          ...PLAN.priorities[0]!,
          score: null,
          level: "insufficient",
          p_other_band: 0.667,
          reason:
            "The satellite saw too little clear water to score, so a sample is the only answer.",
        },
      ],
    };
    render(<SamplingPlanView plan={unscored} />);
    expect(screen.getByText("No clear view")).toBeInTheDocument();
    expect(screen.queryByText(/insufficient/i)).not.toBeInTheDocument();
  });

  it("lists water bodies in priority order with the chance and the reason", () => {
    render(<SamplingPlanView plan={PLAN} />);
    const items = screen.getAllByRole("listitem");
    expect(items[0]).toHaveTextContent("1Lake Erie, western basin");
    expect(items[0]).toHaveTextContent(/44 %\s*chance a lab sample changes the level/);
    expect(items[0]).not.toHaveTextContent("Drinking water");
    expect(items[1]).toHaveTextContent("Drinking water");
    expect(items[1]).toHaveTextContent("seen by satellite today");
    expect(screen.getByRole("link", { name: /Rawal Lake/ })).toHaveAttribute(
      "href",
      "/sessions/s2",
    );
  });

  it("states how uncertainty is set and that it is measured", () => {
    render(<SamplingPlanView plan={PLAN} />);
    const note = screen.getByText(/Uncertainty: the spread of the last 5/);
    expect(screen.getByText("How this is ranked")).toBeInTheDocument();
    expect(note).toHaveTextContent("or 8 points with fewer than three, plus 0.5 points per day");
    expect(note).toHaveTextContent("measured against NOAA lab samples");
    expect(note).toHaveTextContent(
      "Drinking-water sources carry weight 2. 7 water bodies considered.",
    );
  });

  it("explains what to do when there is nothing to rank", () => {
    render(<SamplingPlanView plan={{ ...PLAN, priorities: [], water_bodies_considered: 0 }} />);
    expect(screen.getByText(/Complete an assessment/)).toBeInTheDocument();
  });
});
