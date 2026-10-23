import { describe, expect, it } from "vitest";
import { render, screen, within } from "@testing-library/react";

import { LiveChecksView, confidenceLine, placeName } from "@/components/verified/live-checks";
import type { LiveReport } from "@/lib/api-types";

const LIVE: LiveReport = {
  upstream: {
    checked_at: "2026-10-19T06:11:09+00:00",
    healthy: false,
    new_baselines: [],
    job_url: "https://gitlab.example/jobs/7",
    issue: { iid: 9, title: "Earth Truth: upstream", url: "https://gitlab.example/issues/9" },
    lakes: [
      { site: "erie_west", acquired: "2026-10-07", baseline: "05.13", level: "low", failing: [] },
      {
        site: "winam_gulf",
        acquired: "2026-10-14",
        baseline: "05.13",
        level: "medium",
        failing: [{ check: "dark_water_nir_p10", value: 0.04, limit: 0.03 }],
      },
      { site: "atitlan", skipped: "no scene with <20% cloud", failing: [] },
    ],
  },
  science: {
    window_days: 7,
    recent: { n: 29, by_level: { high: 21, medium: 7, low: 1 }, insufficient_share: 0 },
    previous: { n: 0, by_level: {}, insufficient_share: null },
    status: "too_few",
  },
  models: {
    status: "ok",
    models: [
      { name: "gemini-2.5-flash", available: true },
      { name: "gemini-3.5-flash-lite", available: true },
    ],
  },
};

describe("LiveChecks", () => {
  it("shows each watched lake, the failing check and its evidence issue", () => {
    render(<LiveChecksView live={LIVE} />);
    expect(screen.getByText(/1 lake fails a physics check/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /evidence: #9/i })).toHaveAttribute(
      "href",
      "https://gitlab.example/issues/9",
    );
    const lakes = screen.getByRole("list", { name: /watched lakes/i });
    expect(within(lakes).getByText("Winam Gulf")).toBeInTheDocument();
    expect(
      within(lakes).getByText("water too bright in near-infrared: 0.040, limit 0.030"),
    ).toBeInTheDocument();
    expect(within(lakes).getByText("cloud: no clear scene")).toBeInTheDocument();
    expect(screen.getByText("29")).toBeInTheDocument();
    expect(
      screen.getByText("Confidence: 21 high · 7 medium · 1 low · 0 not enough water"),
    ).toBeInTheDocument();
    expect(screen.getByText(/too few to compare/i)).toBeInTheDocument();
    expect(screen.getByText(/of 2 served/)).toBeInTheDocument();
  });

  it("says so when GitLab could not be read", () => {
    render(<LiveChecksView live={{ ...LIVE, upstream: null }} />);
    expect(screen.getByText(/could not be read from gitlab/i)).toBeInTheDocument();
  });

  it("shows a failure a person recorded as known as a known lake condition, with the reason", () => {
    const winam = LIVE.upstream!.lakes[1]!;
    const known: LiveReport = {
      ...LIVE,
      upstream: {
        ...LIVE.upstream!,
        healthy: true,
        issue: null,
        lakes: [
          LIVE.upstream!.lakes[0]!,
          { ...winam, failing: [{ ...winam.failing[0]!, known: "a dense bloom in the gulf" }] },
        ],
      },
    };
    render(<LiveChecksView live={known} />);
    expect(
      screen.getByText(
        "Today every watched lake passes the physics checks, apart from 1 known lake condition.",
      ),
    ).toBeInTheDocument();
    const lakes = screen.getByRole("list", { name: /watched lakes/i });
    expect(within(lakes).getByText(/known condition · 2026-10-14/)).toBeInTheDocument();
    expect(
      within(lakes).getByText(/known lake condition: a dense bloom in the gulf/),
    ).toBeInTheDocument();
  });

  it("names places plainly", () => {
    expect(placeName("titicaca_puno")).toBe("Titicaca Puno");
  });
});

describe("LiveChecks, models not checked", () => {
  it("says the check could not run instead of 0 served", () => {
    render(
      <LiveChecksView
        live={{
          ...LIVE,
          models: { status: "unknown", models: [{ name: "gemini-2.5-flash", available: null }] },
        }}
      />,
    );
    expect(screen.getByText(/could not be checked just now/i)).toBeInTheDocument();
    expect(screen.queryByText(/of 1 served/)).toBeNull();
  });
});

describe("confidenceLine", () => {
  it("counts looks scored before confidence was recorded, so the parts add up", () => {
    expect(confidenceLine({ high: 2, insufficient: 3, unknown: 4 })).toBe(
      "Confidence: 2 high · 0 medium · 0 low · 3 not enough water · 4 not rated",
    );
  });
});

describe("Data provider contract", () => {
  const provider = {
    checked: true,
    healthy: false,
    affects_aqualens: false,
    issue: { iid: 12, title: "Data provider contract", url: "https://gitlab.example/issues/12" },
    clauses: [
      {
        name: "nodata_declared",
        severity: "break",
        expected: "GDAL_NODATA 0 on every band file",
        detail: "tools that trust the file header see empty pixels as data",
        passing: 0,
        failing: [{ site: "rawal", scene: "S2B_R", observed: "GDAL_NODATA: B04 none" }],
      },
      {
        name: "nodata_pixels_unscored",
        severity: "break",
        expected: "0",
        detail: "AquaLens masks DN 0 itself",
        passing: 7,
        failing: [],
      },
      {
        name: "scale_offset_published",
        severity: "info",
        expected: "raster:bands scale 0.0001 and the baseline's offset",
        detail: "known upstream gap",
        passing: 0,
        failing: [{ site: "rawal", scene: "S2B_R", observed: "no raster:bands scale/offset" }],
      },
    ],
  };

  it("says the provider changed, whether AquaLens is affected, and links the evidence", () => {
    render(<LiveChecksView live={{ ...LIVE, upstream: { ...LIVE.upstream!, provider } }} />);
    expect(
      screen.getByText(
        /the data provider changed: 1 clause no longer holds\. aquaLens's results are not affected\./i,
      ),
    ).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /evidence: #12/i })).toHaveAttribute(
      "href",
      "https://gitlab.example/issues/12",
    );
    const clauses = screen.getByRole("list", { name: /data provider checks/i });
    expect(within(clauses).getByText("Image files mark their empty pixels")).toBeInTheDocument();
    expect(within(clauses).getByText("fails · 1 of 1 lakes")).toBeInTheDocument();
    expect(within(clauses).getByText("holds · 7 of 7 lakes")).toBeInTheDocument();
    expect(within(clauses).getByText("note · 1 of 1 lakes")).toBeInTheDocument();
  });

  it("is quiet when the provider still holds, and absent for reports without it", () => {
    const fine = { ...provider, healthy: true, clauses: [provider.clauses[1]!], issue: null };
    const { unmount } = render(
      <LiveChecksView live={{ ...LIVE, upstream: { ...LIVE.upstream!, provider: fine } }} />,
    );
    expect(
      screen.getByText("Planetary Computer still delivers what AquaLens's science assumes."),
    ).toBeInTheDocument();
    unmount();
    render(<LiveChecksView live={LIVE} />);
    expect(screen.queryByRole("list", { name: /data provider checks/i })).not.toBeInTheDocument();
  });

  it("never shows a check that could not be read as holding", () => {
    const unread = {
      ...provider,
      healthy: true,
      clauses: [{ ...provider.clauses[1]!, passing: 0, unread: 7 }],
      issue: null,
    };
    render(
      <LiveChecksView live={{ ...LIVE, upstream: { ...LIVE.upstream!, provider: unread } }} />,
    );
    const clauses = screen.getByRole("list", { name: /data provider checks/i });
    expect(within(clauses).getByText("not read · 7 lakes")).toBeInTheDocument();
    expect(within(clauses).queryByText(/holds/)).not.toBeInTheDocument();
  });
});
