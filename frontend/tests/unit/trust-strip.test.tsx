import { afterEach, describe, expect, it, vi } from "vitest";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";

import {
  TrustStrip,
  TrustStripView,
  checkedWhen,
  trustItems,
} from "@/components/session/trust-strip";
import { api } from "@/lib/api-client";
import type { LiveReport, VerifiedReport } from "@/lib/api-types";

afterEach(() => vi.restoreAllMocks());

const NOW = new Date("2026-10-25T12:00:00Z");

const VERIFIED = {
  build: { version: "1.1.0", revision: "abc1234", science_version: "1.1.0" },
  earth_truth: {
    status: "pass",
    checked_at: "2026-10-25T10:46:00Z",
    runtime_ms: 1257,
    summary: {
      sites: 20,
      invariant_failures: 0,
      new_violations: [],
      known_violations: [],
      resolved_known_violations: [],
      sites_with_regressions: 0,
      status: "pass",
      exit_code: 0,
      passed: true,
    },
    sites: [],
    cross_baseline: [],
  },
  restatements: { total: 0, latest: [] },
  footprint: null,
  lab_truth: null,
  approvals: [],
  sources: [],
} as unknown as VerifiedReport;

const LIVE: LiveReport = {
  upstream: {
    checked_at: "2026-10-25T06:18:46+00:00",
    healthy: true,
    new_baselines: [],
    lakes: [],
    job_url: "https://gitlab.example/jobs/1",
    provider: { checked: true, healthy: true, affects_aqualens: false, clauses: [] },
  },
  science: {
    window_days: 7,
    recent: { n: 13, by_level: { high: 11, medium: 2 }, insufficient_share: 0 },
    previous: { n: 27, by_level: { high: 19, medium: 7, low: 1 }, insufficient_share: 0 },
    status: "ok",
  },
  models: { status: "ok", models: [{ name: "gemini-3.5-flash-lite", available: true }] },
};

describe("checkedWhen", () => {
  it("says today, yesterday or the date, by UTC day", () => {
    expect(checkedWhen("2026-10-25T00:30:00Z", NOW)).toBe("today");
    expect(checkedWhen("2026-10-24T23:30:00Z", NOW)).toBe("yesterday");
    expect(checkedWhen("2026-10-21T09:00:00Z", NOW)).toBe("on 21 Oct");
    expect(checkedWhen(null, NOW)).toBe("not yet");
    expect(checkedWhen("not a date", NOW)).toBe("not yet");
  });
});

describe("trustItems", () => {
  it("gives one fact per report that loaded, and none for a report that did not", () => {
    expect(trustItems(undefined, undefined, "1.1.0", NOW)).toEqual([]);
    const only = trustItems(VERIFIED, undefined, "1.1.0", NOW);
    expect(only).toHaveLength(1);
    expect(only[0]).toEqual({
      label: "Science 1.1.0",
      value: "every physics check passes on 20 real scenes, checked today",
      tone: "ok",
    });
  });

  it("names the checked science version, notes an older result, the provider contract and the models", () => {
    const items = trustItems(VERIFIED, LIVE, "1.0.0", NOW);
    // The checks ran on the current build (1.1.0); the result's older version is noted, not claimed.
    expect(items.map((i) => i.label)).toEqual(["Science 1.1.0", "Data provider", "AI explanation"]);
    expect(items[0]).toEqual({
      label: "Science 1.1.0",
      value:
        "every physics check passes on 20 real scenes, checked today (this result was made with 1.0.0)",
      tone: "ok",
    });
    expect(items[1]).toEqual({
      label: "Data provider",
      value: "delivers what the science assumes, checked today",
      tone: "ok",
    });
    expect(items[2]).toEqual({ label: "AI explanation", value: "models available", tone: "ok" });
  });

  it("warns when physics checks fail, when a provider change affects results, or a model is down", () => {
    const failing = {
      ...VERIFIED,
      earth_truth: {
        ...VERIFIED.earth_truth,
        checked_at: "2026-10-21T09:00:00Z",
        summary: { ...VERIFIED.earth_truth.summary, invariant_failures: 3, passed: false },
      },
    } as VerifiedReport;
    const broken: LiveReport = {
      ...LIVE,
      upstream: {
        ...LIVE.upstream!,
        provider: { checked: true, healthy: false, affects_aqualens: true, clauses: [] },
      },
      models: { status: "degraded", models: [{ name: "gemini-3.5-flash-lite", available: false }] },
    };
    const items = trustItems(failing, broken, null, NOW);
    expect(items[0]).toEqual({
      label: "Science 1.1.0",
      value: "3 physics checks fail on the 20 real reference scenes, checked on 21 Oct",
      tone: "warn",
    });
    const notPassed = {
      ...VERIFIED,
      earth_truth: {
        ...VERIFIED.earth_truth,
        summary: { ...VERIFIED.earth_truth.summary, invariant_failures: 0, passed: false },
      },
    } as VerifiedReport;
    expect(trustItems(notPassed, undefined, "1.1.0", NOW)[0]).toEqual({
      label: "Science 1.1.0",
      value:
        "physics checks did not pass: new violations or regressions on the 20 reference scenes, checked today",
      tone: "warn",
    });
    expect(items[1]).toMatchObject({
      tone: "warn",
      value: expect.stringMatching(/affects results/),
    });
    expect(items[2]).toEqual({
      label: "AI explanation",
      value: "a model is unavailable; the standard explanation is used",
      tone: "warn",
    });
  });

  it("says when the provider has not been checked, and when a change does not affect results", () => {
    const unchecked: LiveReport = {
      ...LIVE,
      upstream: null,
      models: { status: "not checked", models: [] },
    };
    expect(trustItems(undefined, unchecked, null, NOW)).toEqual([
      { label: "Data provider", value: "not checked yet", tone: "muted" },
      { label: "AI explanation", value: "models not checked", tone: "muted" },
    ]);
    const harmless: LiveReport = {
      ...LIVE,
      upstream: {
        ...LIVE.upstream!,
        provider: { checked: true, healthy: false, affects_aqualens: false, clauses: [] },
      },
    };
    expect(trustItems(undefined, harmless, null, NOW)[0]).toEqual({
      label: "Data provider",
      value: "a change was found; results are not affected",
      tone: "ok",
    });
  });
});

describe("TrustStripView", () => {
  it("keeps a labelled region while loading and says when nothing could be loaded", () => {
    const { rerender } = render(<TrustStripView items={[]} loading />);
    expect(screen.getByRole("region", { name: "How this result is checked" })).toBeInTheDocument();
    expect(screen.getByRole("status")).toHaveTextContent(/Loading the checks/);
    rerender(<TrustStripView items={[]} loading={false} />);
    expect(screen.getByText(/could not be loaded right now/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /See the evidence/ })).toHaveAttribute(
      "href",
      "/verified",
    );
  });
});

describe("TrustStrip", () => {
  it("fetches both reports and renders the facts", async () => {
    vi.spyOn(api, "getVerified").mockResolvedValue(VERIFIED);
    vi.spyOn(api, "getLive").mockResolvedValue(LIVE);
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={client}>
        <TrustStrip scienceVersion="1.1.0" />
      </QueryClientProvider>,
    );
    expect(await screen.findByText("Science 1.1.0")).toBeInTheDocument();
    expect(screen.getByText(/every physics check passes on 20 real scenes/)).toBeInTheDocument();
    expect(screen.getByText("Data provider")).toBeInTheDocument();
    expect(screen.getByText(/models available/)).toBeInTheDocument();
  });
});
