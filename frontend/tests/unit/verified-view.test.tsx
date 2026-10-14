import { describe, expect, it } from "vitest";
import { render, screen, within } from "@testing-library/react";

import { VerifiedReportView } from "@/components/verified/verified-view";
import type { InvariantCheck, ReferenceSite, VerifiedReport } from "@/lib/api-types";

const REASON = "Sentinel-2 offset is not applied, so water reads too bright.";

const check = (over: Partial<InvariantCheck>): InvariantCheck => ({
  name: "dark_water_nir_p10",
  passed: true,
  value: 0.01,
  threshold: 0.03,
  detail: "10th percentile of NIR reflectance",
  known: false,
  reason: null,
  ...over,
});

const site = (over: Partial<ReferenceSite>): ReferenceSite => ({
  id: "rawal_2025",
  name: "Rawal Lake, Islamabad",
  kind: "water",
  lon: 73.125,
  lat: 33.7,
  item_id: "S2B_MSIL2A_20250501T053649_R005_T43SCT",
  processing_baseline: "05.11",
  score: 35.99,
  level: "medium",
  water_fraction: 0.9,
  invariants: [check({})],
  regressions: [],
  ...over,
});

function report(over: Partial<VerifiedReport["earth_truth"]> = {}): VerifiedReport {
  const sites = [
    site({
      invariants: [check({ passed: false, known: true, reason: REASON, value: 0.158 })],
    }),
    site({ id: "erie_2021", name: "Lake Erie, 2021", processing_baseline: "03.00" }),
  ];
  return {
    build: { version: "1.0.0", revision: "abcdef1234", science_version: "1.0.0" },
    earth_truth: {
      status: "known",
      checked_at: "2026-10-13T18:00:00+00:00",
      runtime_ms: 512.3,
      summary: {
        sites: 2,
        invariant_failures: 1,
        new_violations: [],
        known_violations: ["rawal_2025/dark_water_nir_p10"],
        resolved_known_violations: [],
        sites_with_regressions: 0,
        status: "known",
        exit_code: 3,
        passed: false,
      },
      sites,
      cross_baseline: [
        check({ name: "cross_baseline_nir_p10", passed: false, known: true, reason: REASON }),
      ],
      ...over,
    },
    restatements: { total: 0, latest: [] },
    footprint: null,
    lab_truth: null,
    sources: [
      { name: "Copernicus Sentinel-2 L2A", role: "Reflectance", licence: "Open", url: "https://x" },
    ],
  };
}

describe("VerifiedReportView", () => {
  it("states known issues plainly, with the reason once", () => {
    render(<VerifiedReportView report={report()} />);
    const banner = screen.getByRole("status");
    expect(within(banner).getByText(/known issues, tracked and being fixed/i)).toBeInTheDocument();
    expect(within(banner).getAllByText(REASON)).toHaveLength(1);
  });

  it("labels every check in plain language with a non-colour state", () => {
    render(<VerifiedReportView report={report()} />);
    expect(screen.getAllByText("Clear water is dark in near-infrared").length).toBeGreaterThan(0);
    expect(screen.getAllByText(/: known issue/).length).toBeGreaterThan(0);
    expect(screen.getByText(/measured 0\.158 · limit 0\.030/)).toBeInTheDocument();
    expect(screen.getByText(/ESA baseline 03\.00/)).toBeInTheDocument();
  });

  it("explains the empty restatement log and lists sources", () => {
    render(<VerifiedReportView report={report()} />);
    expect(screen.getByText(/no assessment has been restated yet/i)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /copernicus sentinel-2 l2a/i })).toHaveAttribute(
      "href",
      "https://x",
    );
  });

  it("flags a new failure loudly", () => {
    const failing = report({
      status: "fail",
      sites: [site({ invariants: [check({ passed: false, known: false })] })],
    });
    render(<VerifiedReportView report={failing} />);
    expect(screen.getByText(/a new problem was found/i)).toBeInTheDocument();
    expect(screen.getByText("new failure")).toBeInTheDocument();
  });

  it("shows restated scores on the 0-100 scale", () => {
    const withRows = report();
    withRows.restatements = {
      total: 1,
      latest: [
        {
          id: "00000000-0000-0000-0000-000000000001",
          session_id: "00000000-0000-0000-0000-000000000002",
          from_version: "1.0.0",
          to_version: "1.1.0",
          old_score: 0.353,
          new_score: 0.162,
          old_level: "medium",
          new_level: "low",
          reason: "Radiometric offset applied",
          release_url: null,
          scene_id: null,
          created_at: "2026-10-20T10:00:00+00:00",
        },
      ],
    };
    render(<VerifiedReportView report={withRows} />);
    expect(screen.getByText("35.3 → 16.2")).toBeInTheDocument();
    expect(screen.getByText("v1.0.0 → v1.1.0")).toBeInTheDocument();
  });
});
