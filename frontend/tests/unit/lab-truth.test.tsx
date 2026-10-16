import { describe, expect, it } from "vitest";
import { render, screen, within } from "@testing-library/react";

import { LabTruthSection } from "@/components/verified/lab-truth";
import type { LabTruth } from "@/lib/api-types";

const block = (n: number, rho: number | null, bias: number, band: number) => ({
  n,
  spearman_rho: rho,
  ci95: rho === null ? null : ([rho - 0.1, rho + 0.05] as [number, number]),
  chla_estimate: {
    median_abs_error_ug_l: Math.abs(bias),
    median_bias_ug_l: bias,
    who_band_agreement: band,
  },
  microcystin_at_or_above_epa: 1,
  of_those_flagged_medium_or_high: 0,
});

const LAB: LabTruth = {
  overall: { ...block(213, 0.786, -5.88, 0.535), microcystin_at_or_above_epa: 3 },
  by_era: {
    "before 04.00": block(174, 0.785, -5.2, 0.58),
    "04.00 onwards (offset)": block(39, 0.856, -13.12, 0.333),
  },
  epa_microcystin_ug_l: 8,
  first_sample: "2016-07-18",
  last_sample: "2022-10-11",
};

describe("LabTruthSection", () => {
  it("leads with the rank correlation and its interval", () => {
    render(<LabTruthSection lab={LAB} />);
    expect(
      screen.getByRole("heading", { name: "Checked against lab samples" }),
    ).toBeInTheDocument();
    expect(screen.getByText("0.79")).toBeInTheDocument();
    expect(screen.getByText(/95 % interval 0\.69–0\.84/)).toBeInTheDocument();
    expect(screen.getByText(/matched 213 of their samples \(2016–\s*2022\)/)).toBeInTheDocument();
  });

  it("shows each Sentinel-2 era, offset first, and is honest about toxins", () => {
    render(<LabTruthSection lab={LAB} />);
    const rows = within(screen.getByRole("table")).getAllByRole("row").slice(1);
    expect(rows[0]).toHaveTextContent("04.00 onwards (offset)39");
    expect(rows[0]).toHaveTextContent("−13.1 µg/L");
    expect(rows[0]).toHaveTextContent("33 %");
    expect(rows[1]).toHaveTextContent("58 %");
    expect(
      screen.getByText(/Only 3 matched samples reached the US EPA microcystin/),
    ).toBeInTheDocument();
  });

  it("states what the risk level catches and its false alarms", () => {
    const risk_level = {
      who_band_agreement: 0.6,
      alert_level_1_or_above: 143,
      of_those_flagged_medium_or_high: 122,
      below_alert_level_1: 70,
      of_those_flagged_medium_or_high_anyway: 20,
      alert_precision: 0.859,
      alert_recall: 0.853,
    };
    render(<LabTruthSection lab={{ ...LAB, overall: { ...LAB.overall, risk_level } }} />);
    expect(screen.getByRole("heading", { name: "What the risk level flags" })).toBeInTheDocument();
    expect(screen.getByText("122 of 143")).toBeInTheDocument();
    expect(screen.getByText("20 of 70")).toBeInTheDocument();
    expect(screen.getByText(/the false alarms/)).toBeInTheDocument();
    expect(screen.getByText("60 %")).toBeInTheDocument();
    expect(screen.getByText("86 %")).toBeInTheDocument();
    expect(screen.getByText(/precision/)).toBeInTheDocument();
    expect(screen.getByText("85 %")).toBeInTheDocument();
  });

  it("leaves the block out when the API has no risk-level figures", () => {
    render(<LabTruthSection lab={LAB} />);
    expect(screen.queryByText("What the risk level flags")).not.toBeInTheDocument();
  });
});
