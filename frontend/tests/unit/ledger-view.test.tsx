import { describe, expect, it } from "vitest";
import { fireEvent, render, screen, within } from "@testing-library/react";

import { agentName, groupEntries, LedgerDetail } from "@/components/verified/ledger-view";
import { duration, loopHeading, LoopTimeline, tokens } from "@/components/verified/loop-timeline";
import type { Ledger, LedgerEntry } from "@/lib/api-types";

let n = 0;
const entry = (over: Partial<LedgerEntry>): LedgerEntry => {
  n += 1;
  return {
    kind: "person-note",
    subject: "#7",
    at: `2026-10-16T20:${String(n).padStart(2, "0")}:00Z`,
    actor: "talhaabidj1",
    actor_type: "person",
    summary: "",
    url: `https://gitlab.example/p/${n}`,
    api: `projects/1/x/${n}`,
    sha256: `${n}`.padEnd(64, "a"),
    chain: `${n}`.padEnd(64, "c"),
    ...over,
  };
};

const OPENED = entry({ kind: "issue-opened", summary: "Earth Truth: upstream check failing" });
const GO_AHEAD = entry({ summary: "@ai-aqualens-science-fix go-ahead on proposal" });
const ENTRIES: LedgerEntry[] = [
  OPENED,
  GO_AHEAD,
  entry({
    kind: "agent-started",
    actor: "ai-aqualens-science-fix",
    actor_type: "agent",
    agent: "Science Fix",
    summary: "Science Fix started",
  }),
  entry({ kind: "mr-opened", subject: "!68", summary: "Record scene diagnostics" }),
  entry({
    kind: "commits",
    subject: "!68",
    actor: "Science Fix",
    actor_type: "agent",
    summary: "1 commit, 0 by people, 1 by Science Fix",
  }),
  entry({
    kind: "job",
    subject: "!68",
    job: "science-gate",
    status: "success",
    summary: "science-gate: success",
  }),
  entry({ kind: "merged", subject: "!68", summary: "Record scene diagnostics" }),
  entry({ kind: "mr-opened", subject: "!70", summary: "Docs" }),
  entry({ kind: "merged", subject: "!70", summary: "Docs" }),
  entry({
    kind: "job",
    subject: "release",
    job: "release",
    status: "success",
    summary: "release: success",
  }),
  entry({ kind: "published", subject: "v1.1.0", summary: "published AquaLens v1.1.0" }),
];

const LEDGER: Ledger = {
  version: "1.1.0",
  tag: "v1.1.0",
  built_at: "2026-10-17T13:25:34Z",
  head: "5d78853f08919a90".padEnd(64, "0"),
  ok: true,
  counts: {
    merge_requests: 2,
    person_entries: 8,
    agent_entries: 2,
    agents_started: 1,
    agent_commits: 1,
  },
  rules: [
    {
      id: "agent-commits-after-go-ahead",
      text: "Every commit by an agent came after a science owner started that agent.",
      checked: 1,
      status: "pass",
      failures: [],
    },
  ],
  commit: "6939b2c0d090dfb8",
  previous_tag: null,
  chain_intact: true,
  science_owners: ["talhaabidj1"],
  links: { "!68": ["#7"] },
  entries: ENTRIES,
};

describe("approval ledger", () => {
  it("names agents by what they are, not by their service account", () => {
    expect(agentName("ai-aqualens-science-fix-proposal-gitlab-ai-hackathon")).toBe(
      "Science Fix Proposal",
    );
    expect(agentName("duo-code-review-gitlab-ai-hackathon")).toBe("Duo Code Review");
    expect(agentName("GitLabDuo")).toBe("GitLab Duo");
  });

  it("groups entries by issue and merge request, with the release job and release together", () => {
    const groups = groupEntries(ENTRIES);
    expect(groups.map((g) => g.subject)).toEqual(["#7", "!68", "!70", "release"]);
    expect(groups.map((g) => g.loop)).toEqual([true, true, false, false]);
    expect(groups[0]?.title).toBe("Earth Truth: upstream check failing");
    expect(groups[3]?.title).toBe("Release pipeline");
    expect(groups[3]?.entries).toHaveLength(2);
  });

  it("opens the agent loop, keeps the rest closed and shows each entry's hashes", () => {
    const { container } = render(<LedgerDetail ledger={LEDGER} />);
    const details = [...container.querySelectorAll("details")];
    expect(details.map((d) => d.open)).toEqual([true, true, false, false]);
    expect(screen.getByText(/2 issues and merge requests involved an agent/)).toBeInTheDocument();
    expect(screen.getByText("science-gate")).toBeInTheDocument();
    expect(
      screen.getByText(
        `sha256 ${GO_AHEAD.sha256.slice(0, 12)} · chain ${GO_AHEAD.chain.slice(0, 12)}`,
      ),
    ).toBeInTheDocument();
    expect(
      screen.getByText(/python ci\/approval_ledger\.py verify backend\/ledgers\/v1\.1\.0\.json/),
    ).toBeInTheDocument();
  });

  it("filters to agents only", () => {
    render(<LedgerDetail ledger={LEDGER} />);
    const filter = screen.getByRole("group", { name: /show entries by/i });
    fireEvent.click(within(filter).getByRole("button", { name: "Agents" }));
    expect(within(filter).getByRole("button", { name: "Agents" })).toHaveAttribute(
      "aria-pressed",
      "true",
    );
    expect(screen.queryByText(/go-ahead on proposal/)).toBeNull();
    expect(screen.getAllByText("Science Fix").length).toBeGreaterThan(0);
    // Groups without agent entries disappear rather than show empty.
    expect(screen.queryByText("Docs")).toBeNull();
  });
});

describe("LoopTimeline", () => {
  const loop = {
    mr: "!68",
    mr_url: "https://gitlab.example/mr/68",
    issue: "#7",
    issue_url: "https://gitlab.example/issues/7",
    title: "Record scene diagnostics",
    opened_at: "2026-10-16T20:16:00Z",
    merged_at: "2026-10-17T06:04:00Z",
    released_at: "2026-10-17T06:33:00Z",
    hours_to_merge: 9.8,
    hours_to_release: 0.5,
    go_aheads: 7,
    agent_runs: 7,
    agent_commits: 1,
    person_actions: 17,
    steps: [
      {
        stage: "plan",
        kind: "status",
        at: "2026-10-16T20:20:00Z",
        actor: "owner",
        actor_type: "person" as const,
        summary: "set status to **In progress**",
        url: "https://gitlab.example/issues/7#note_1",
      },
      {
        stage: "create",
        kind: "agent-started",
        at: "2026-10-16T20:20:05Z",
        actor: "ai-aqualens-science-triage-gitlab-ai-hackathon",
        actor_type: "agent" as const,
        agent: "Science Triage",
        summary: "Science Triage started",
        url: "https://gitlab.example/issues/7#note_2",
      },
    ],
  };

  it("shows the stages touched, the numbers and every step with its link", () => {
    render(
      <LoopTimeline
        loop={loop}
        others={[{ ...loop, mr: "!42", title: "Offset fix", hours_to_merge: 1.6 }]}
      />,
    );
    expect(screen.getByRole("heading", { name: /one science fix/i })).toBeInTheDocument();
    const stages = screen.getByRole("list", { name: /lifecycle stages/i });
    expect(within(stages).getByText("Plan").parentElement).toHaveAttribute("data-touched", "true");
    expect(within(stages).getByText("Deploy").parentElement).toHaveAttribute(
      "data-touched",
      "false",
    );
    expect(screen.getByText("9.8 h")).toBeInTheDocument();
    expect(screen.getByText("30 min").closest("div")).toHaveTextContent("from merge to release");
    fireEvent.click(screen.getByRole("button", { name: /every step \(2\)/i }));
    expect(screen.getByText("@owner")).toBeInTheDocument(); // the recorded account, not a role
    expect(screen.getByRole("link", { name: /science triage started/i })).toHaveAttribute(
      "href",
      "https://gitlab.example/issues/7#note_2",
    );
    expect(screen.getByRole("region", { name: /earlier fixes/i })).toHaveTextContent("MR 42");
  });

  it("shows what the fix's agents cost when their sessions were counted", () => {
    const cost = {
      sessions: 6,
      of_runs: 7,
      calls: 120,
      tokens: { input: 2_000, cache_write: 300_000, cache_read: 1_500_000, output: 40_000 },
      runner_seconds: 900,
      energy_wh: { median: 29.5, p5: 8.1, p95: 120.2 },
      co2e_g: { median: 8.4, p5: 2.2, p95: 38.0 },
      water_ml: { median: 31.2, p5: 12.0, p95: 120.0 },
      model_share: 0.97,
    };
    const { rerender } = render(<LoopTimeline loop={{ ...loop, agent_footprint: cost }} />);
    const panel = screen.getByText(/what this fix's agents cost/i).closest("div")!;
    expect(panel).toHaveTextContent("8.40 g CO₂e");
    expect(panel).toHaveTextContent("120 model calls");
    expect(panel).toHaveTextContent("1.8 M tokens (81 % read from cache) in 6 of its 7 agent runs");
    expect(within(panel).getByRole("link", { name: /how it is counted/i })).toBeInTheDocument();
    rerender(<LoopTimeline loop={loop} />);
    expect(screen.queryByText(/what this fix's agents cost/i)).not.toBeInTheDocument();
    expect(tokens(950)).toBe("950");
    expect(tokens(12_400)).toBe("12 k");
  });

  it("names a security fix as one", () => {
    expect(loopHeading({ kind: "security" })).toMatch(/security fix/);
    expect(loopHeading({})).toMatch(/science fix/);
    render(
      <LoopTimeline
        loop={{ ...loop, kind: "security" }}
        others={[{ ...loop, mr: "!42", kind: "security" }]}
      />,
    );
    expect(screen.getByRole("heading", { name: /one security fix/i })).toBeInTheDocument();
    expect(screen.getByRole("region", { name: /earlier fixes/i })).toHaveTextContent("Security:");
  });

  it("writes durations a person reads at a glance", () => {
    expect(duration(0.2)).toBe("12 min");
    expect(duration(9.84)).toBe("9.8 h");
    expect(duration(55)).toBe("2.3 days");
    expect(duration(null)).toBe("–");
  });
});
