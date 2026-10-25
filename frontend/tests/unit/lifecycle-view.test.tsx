import { afterEach, describe, expect, it, vi } from "vitest";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, within } from "@testing-library/react";

import {
  LifecycleReportView,
  LifecycleView,
  STAGE_NAMES,
  stripParts,
  utcDay,
  utcWhen,
} from "@/components/verified/lifecycle-view";
import { api, BackendError } from "@/lib/api-client";
import type { LifecycleReport } from "@/lib/api-types";

afterEach(() => vi.restoreAllMocks());

const stage = (id: string, over: Partial<LifecycleReport["stages"][number]> = {}) => ({
  id,
  result: "ok" as const,
  last_run_at: "2026-10-25T06:00:00Z",
  facts: [`${id} fact`],
  links: [{ title: `${id} job`, url: `https://g/jobs/${id}` }],
  ...over,
});

const REPORT: LifecycleReport = {
  generated_at: "2026-10-25T12:00:00Z",
  project_url: "https://g/aqualens",
  job_url: "https://g/jobs/7",
  main: {
    sha: "abc",
    status: "success",
    url: "https://g/p/3",
    green_since: "2026-10-24T08:00:00Z",
    failing_issue: null,
  },
  release: {
    version: "1.1.0",
    tag: "v1.1.0",
    built_at: "2026-10-17T13:43:37Z",
    ok: true,
    counts: { merge_requests: 63 },
    rules_pass: 4,
    rules: 4,
  },
  production: { deployed: false },
  stages: [
    stage("plan", {
      result: "warn",
      facts: ["Upstream Watch read 10 of 11 watched lakes", "1 lake fails a physics check"],
    }),
    stage("create"),
    stage("verify"),
    stage("package"),
    stage("secure"),
    stage("release"),
    stage("configure", {
      result: "none",
      last_run_at: null,
      facts: ["deploy-production: not run yet"],
      links: [],
    }),
    stage("monitor"),
    stage("govern"),
  ],
  inbox: {
    url: "https://g/11",
    updated_at: "2026-10-25T10:55:00Z",
    items: [
      {
        kind: "Science question",
        ref: "#16",
        url: "https://g/16",
        title: "Outside check",
        next: "move the issue to In progress",
      },
      {
        kind: "Merge request",
        ref: "!157",
        url: "https://g/mr/157",
        title: "Lockfile",
        next: "review it, then merge or close",
      },
    ],
  },
  incidents: [
    {
      when: "23 Oct 2026, 09:17 UTC",
      what: "The provider contract's first run used 76.7 % more energy",
      found_by: "green-report",
      done: "MR 163: sources read in parallel",
      changed: "the alarm stays on",
      links: [{ title: "MR 163", url: "https://g/mr/163" }],
    },
  ],
  pipelines_footprint: [
    {
      pipeline_id: 3,
      finished_at: "2026-10-25T06:00:00Z",
      sci_g: 0.34,
      energy_joules: 1200,
      url: "https://g/jobs/90",
    },
    {
      pipeline_id: 2,
      finished_at: "2026-10-24T06:00:00Z",
      sci_g: 0.3,
      energy_joules: 1100,
      url: "https://g/jobs/80",
    },
    {
      pipeline_id: 1,
      finished_at: "2026-10-23T06:00:00Z",
      sci_g: 0.6,
      energy_joules: 2000,
      url: "https://g/jobs/70",
    },
  ],
  jobs_scanned: 400,
};

describe("utcWhen and the status strip", () => {
  it("writes times in UTC and says not yet without one", () => {
    expect(utcWhen("2026-10-25T06:18:46+00:00")).toBe("25 Oct 06:18 UTC");
    expect(utcDay("2026-09-17T23:30:00Z")).toBe("17 Sept");
    expect(utcDay(null)).toBe("not yet");
    expect(utcWhen(null)).toBe("not yet");
    expect(utcWhen("nope")).toBe("not yet");
  });

  it("states main, the last release, production and the inbox count", () => {
    expect(stripParts(REPORT)).toEqual([
      "main green since 24 Oct 08:00 UTC",
      "last release v1.1.0, 17 Oct, every ledger rule holds",
      "production: not deployed",
      "2 items wait for a person",
    ]);
    expect(
      stripParts({
        ...REPORT,
        main: { ...REPORT.main, status: "failed", green_since: null },
        release: null,
        production: { deployed: true },
        inbox: { ...REPORT.inbox, items: [] },
      }),
    ).toEqual([
      "main is failing",
      "no release yet",
      "production deployed",
      "nothing waits for a person",
    ]);
    expect(
      stripParts({
        ...REPORT,
        release: { ...REPORT.release!, built_at: "2026-09-17T13:00:00Z" },
      })[1],
    ).toBe("last release v1.1.0, 17 Sept, every ledger rule holds");
  });
});

describe("LifecycleReportView", () => {
  it("renders the nine stages in GitLab's order with their facts, result and links", () => {
    render(<LifecycleReportView report={REPORT} />);
    const names = STAGE_NAMES.map((s) => s.name);
    expect(names).toEqual([
      "Plan",
      "Create",
      "Verify",
      "Package",
      "Secure",
      "Release",
      "Configure",
      "Monitor",
      "Govern",
    ]);
    const plan = screen.getByRole("region", { name: "Plan" });
    expect(within(plan).getByText("needs a look")).toBeInTheDocument();
    expect(within(plan).getByText("1 lake fails a physics check")).toBeInTheDocument();
    expect(within(plan).getByRole("link", { name: "plan job" })).toHaveAttribute(
      "href",
      "https://g/jobs/plan",
    );
    const configure = screen.getByRole("region", { name: "Configure" });
    expect(within(configure).getByText("not run yet")).toBeInTheDocument();
    expect(within(configure).getByText(/Last run not yet/)).toBeInTheDocument();
  });

  it("lists what waits for a person, the incidents and the pipeline footprint", () => {
    render(<LifecycleReportView report={REPORT} />);
    expect(screen.getByRole("link", { name: "#16" })).toHaveAttribute("href", "https://g/16");
    expect(screen.getByText("move the issue to In progress")).toBeInTheDocument();
    expect(screen.getByText(/76.7 % more energy/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "MR 163" })).toBeInTheDocument();
    expect(
      screen.getByText(/3 measured pipelines; median 0.34 g per pipeline/),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("list", {
        name: /Carbon per pipeline, newest first: 0.34 g, 0.30 g, 0.60 g/,
      }),
    ).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "the lifecycle-report job" })).toHaveAttribute(
      "href",
      "https://g/jobs/7",
    );
  });

  it("says when nothing waits, no incident and no pipeline is on record", () => {
    render(
      <LifecycleReportView
        report={{
          ...REPORT,
          inbox: { url: null, updated_at: null, items: [] },
          incidents: [],
          pipelines_footprint: [],
        }}
      />,
    );
    expect(screen.getByText("Nothing waits for a person right now.")).toBeInTheDocument();
    expect(screen.getByText("No incident on record.")).toBeInTheDocument();
    expect(screen.getByText("No measured pipeline yet.")).toBeInTheDocument();
  });
});

describe("LifecycleView", () => {
  function renderView() {
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    return render(
      <QueryClientProvider client={client}>
        <LifecycleView />
      </QueryClientProvider>,
    );
  }

  it("fetches and renders the report", async () => {
    vi.spyOn(api, "getLifecycle").mockResolvedValue(REPORT);
    renderView();
    expect(await screen.findByRole("region", { name: "Govern" })).toBeInTheDocument();
  });

  it("says the report is not built yet on a 503, and could not be loaded on any other error", async () => {
    vi.spyOn(api, "getLifecycle").mockRejectedValue(
      new BackendError(503, "not built", "not built"),
    );
    renderView();
    expect(await screen.findByText(/has not been built yet/)).toBeInTheDocument();
    vi.spyOn(api, "getLifecycle").mockRejectedValue(new TypeError("Failed to fetch"));
    renderView();
    // One retry with the query client's one-second delay comes before the error state.
    expect(
      await screen.findByText(/could not be loaded right now/, {}, { timeout: 5000 }),
    ).toBeInTheDocument();
  });
});
