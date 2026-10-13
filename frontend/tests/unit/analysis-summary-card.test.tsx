import { describe, expect, it } from "vitest";
import { render, screen } from "@testing-library/react";

import { AnalysisSummaryCard } from "@/components/session/analysis-summary-card";
import type { CitizenSummary } from "@/lib/api-types";

const SUMMARY: CitizenSummary = {
  tone: "safe",
  headline: "No warning signs today, based on what the satellite can see",
  bottom_line: "Indicators are in the calm range.",
  safety_for_humans: "h",
  safety_for_pets_and_kids: "p",
  what_we_could_not_check: "w",
  citations: [],
  activities: [
    { key: "swim", label: "Swimming and paddling", verdict: "ok", text: "No warning signs." },
    { key: "pets", label: "Dogs and pets", verdict: "ok", text: "Rinse their coat." },
    { key: "fish", label: "Fishing", verdict: "ok", text: "Follow local advice." },
    { key: "drink", label: "Drinking", verdict: "treat", text: "Never drink untreated water." },
  ],
};

describe("AnalysisSummaryCard", () => {
  it("never calls calm water safe and shows a verdict per activity", () => {
    render(<AnalysisSummaryCard summary={SUMMARY} sceneCapturedAt={null} />);
    expect(screen.queryByText(/likely safe/i)).not.toBeInTheDocument();
    expect(screen.getAllByText("No warning signs").length).toBeGreaterThan(0);
    const list = screen.getByRole("list", { name: /each activity/i });
    expect(list.querySelectorAll("li")).toHaveLength(4);
    expect(screen.getByText("Treat first")).toBeInTheDocument();
  });

  it("says how old the satellite view is", () => {
    const threeDaysAgo = new Date(Date.now() - 3 * 86_400_000).toISOString();
    render(<AnalysisSummaryCard summary={SUMMARY} sceneCapturedAt={threeDaysAgo} />);
    expect(screen.getByText(/seen by satellite 3 days ago/i)).toBeInTheDocument();
  });

  it("still renders summaries stored before activities existed", () => {
    const legacy = { ...SUMMARY, activities: undefined };
    render(<AnalysisSummaryCard summary={legacy} />);
    expect(screen.queryByRole("list", { name: /each activity/i })).not.toBeInTheDocument();
  });
});
