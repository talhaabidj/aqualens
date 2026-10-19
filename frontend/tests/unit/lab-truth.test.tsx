import { describe, expect, it } from "vitest";
import { render, screen, within } from "@testing-library/react";

import { LabTruthSection, OutOfSampleSection } from "@/components/verified/lab-truth";
import type { LabTruth, OutOfSampleLabTruth } from "@/lib/api-types";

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

const RISK = {
  who_band_agreement: 0.5,
  alert_level_1_or_above: 40,
  of_those_flagged_medium_or_high: 30,
  below_alert_level_1: 60,
  of_those_flagged_medium_or_high_anyway: 12,
  alert_precision: 0.714,
  alert_recall: 0.75,
};

const GLORIA: OutOfSampleLabTruth = {
  overall: { ...block(100, 0.61, -2.1, 0.5), risk_level: RISK },
  by_era: { "04.00 onwards (offset)": block(30, 0.5, -3, 0.4) },
  by_region: {
    Oceania: {
      ...block(20, 0.4, -1, 0.5),
      risk_level: { ...RISK, below_alert_level_1: 15, of_those_flagged_medium_or_high_anyway: 4 },
    },
    Europe: { ...block(80, 0.66, -2.5, 0.5), risk_level: RISK },
  },
  samples_considered: 1161,
  countries: ["CH", "IT", "NZ"],
  places: 14,
  first_sample: "2016-06-05",
  last_sample: "2022-05-18",
  source: "GLORIA (Lehmann et al. 2023, Scientific Data)",
  url: "https://doi.org/10.1594/PANGAEA.948492",
  licence: "CC BY 4.0",
};

describe("OutOfSampleSection", () => {
  it("says what makes it out of sample and how many samples it rests on", () => {
    render(<OutOfSampleSection lab={GLORIA} />);
    expect(screen.getByRole("heading", { name: "Checked out of sample" })).toBeInTheDocument();
    expect(screen.getByText(/matched 100 of\s*1,161 lake and river samples/)).toBeInTheDocument();
    expect(screen.getByText(/14 places in\s*3 countries, Lake Erie left out/)).toBeInTheDocument();
    expect(screen.getByText("0.61")).toBeInTheDocument();
    expect(screen.getByText(/no toxin measurements/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /PANGAEA\.948492/ })).toHaveAttribute(
      "href",
      "https://doi.org/10.1594/PANGAEA.948492",
    );
  });

  it("lists regions by sample count with their false alarms", () => {
    render(<OutOfSampleSection lab={GLORIA} />);
    const table = screen.getByRole("table", { name: /by region/i });
    const rows = within(table).getAllByRole("row").slice(1);
    expect(rows[0]).toHaveTextContent("Europe80");
    expect(rows[0]).toHaveTextContent("12 of 60");
    expect(rows[1]).toHaveTextContent("Oceania20");
    expect(rows[1]).toHaveTextContent("4 of 15");
  });
});

describe("YearByYear", () => {
  it("shows each year's correlation and sample count, oldest first", () => {
    render(
      <LabTruthSection
        lab={{
          ...LAB,
          by_year: {
            "2017": block(30, 0.81, -4, 0.6),
            "2016": block(4, null, -4, 0.6),
          },
        }}
      />,
    );
    const years = screen.getByRole("heading", { name: "Year by year" }).parentElement!;
    const cells = within(years).getAllByRole("definition");
    expect(cells.map((c) => c.textContent)).toEqual(["–", "0.81"]);
    expect(within(years).getByText("2016 · 4 samples")).toBeInTheDocument();
  });
});

describe("SampleFirstCheck", () => {
  it("states the result beside the random baseline and its interval", () => {
    render(
      <LabTruthSection
        lab={{
          ...LAB,
          sample_first: {
            days: 28,
            stations_per_day: 6.8,
            top_pick_at_alert_level: { rate: 0.929, ci95: [0.821, 1] },
            random_pick_at_alert_level: 0.71,
            top_pick_is_worst: { rate: 0.554, ci95: [0.375, 0.732] },
            random_pick_is_worst: 0.16,
          },
        }}
      />,
    );
    expect(
      screen.getByRole("heading", { name: /where to sample first, checked/i }),
    ).toBeInTheDocument();
    expect(
      screen.getByText(/the worst one the lab found; a random station: 16 %/),
    ).toBeInTheDocument();
    expect(screen.getByText("55 %")).toBeInTheDocument();
    expect(screen.getByText(/28 survey days/)).toBeInTheDocument();
  });

  it("puts the samples saved in samples and in money", () => {
    render(
      <LabTruthSection
        lab={{
          ...LAB,
          sample_first: {
            days: 28,
            stations_per_day: 6.8,
            top_pick_at_alert_level: { rate: 0.929, ci95: [0.821, 1] },
            random_pick_at_alert_level: 0.71,
            top_pick_is_worst: { rate: 0.554, ci95: [0.375, 0.732] },
            random_pick_is_worst: 0.16,
            samples_to_worst: {
              aqualens: 1.68,
              random: 3.88,
              saved: 2.2,
              saved_ci95: [1.75, 2.62],
            },
            usd_per_sample: 136,
          },
        }}
      />,
    );
    expect(screen.getByText(/samples, against 3\.9 at random/)).toBeInTheDocument();
    expect(
      screen.getByText(/2\.2 fewer \(95 % CI 1\.8–2\.6\), about US\$299 a survey day at US\$136/),
    ).toBeInTheDocument();
  });

  it("is left out when there is no survey day to check", () => {
    render(<LabTruthSection lab={{ ...LAB, sample_first: { days: 0 } }} />);
    expect(screen.queryByRole("heading", { name: /where to sample first/i })).toBeNull();
  });
});
