"use client";

import { useQuery } from "@tanstack/react-query";
import { Bot, ExternalLink, UserRound } from "lucide-react";
import { useMemo, useState } from "react";

import { FadeIn } from "@/components/motion/fade-in";
import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import { ChainBadge, ledgerFile, RuleList, utc } from "@/components/verified/approvals";
import { api } from "@/lib/api-client";
import type { Ledger, LedgerEntry, LedgerEntryKind } from "@/lib/api-types";
import { formatRef } from "@/lib/format";
import { queryKeys } from "@/lib/query-keys";
import { cn } from "@/lib/utils";

const KIND: Record<LedgerEntryKind, string> = {
  "issue-opened": "Opened the issue",
  "mr-opened": "Opened the merge request",
  commits: "Commits",
  "person-note": "Comment",
  "agent-note": "Agent note",
  "agent-started": "Agent started",
  ready: "Marked ready",
  "review-request": "Requested a review",
  approval: "Approved",
  status: "Changed the status",
  assignment: "Assigned",
  label: "Label",
  job: "Pipeline job",
  merged: "Merged",
  published: "Published",
};

/** "ai-aqualens-science-fix-proposal-gitlab-ai-hackathon" -> "Science Fix Proposal": the agent's
 * name; the account name stays in the tooltip. */
export function agentName(account: string): string {
  if (account === "GitLabDuo") return "GitLab Duo";
  const slug = account.replace(/^ai-aqualens-/, "").replace(/-gitlab-ai-hackathon$/, "");
  return slug
    .split("-")
    .map((w) => (w === "duo" ? "Duo" : w.charAt(0).toUpperCase() + w.slice(1)))
    .join(" ");
}

type Filter = "all" | "person" | "agent";

const FILTERS: { id: Filter; label: string }[] = [
  { id: "all", label: "Everything" },
  { id: "person", label: "People" },
  { id: "agent", label: "Agents" },
];

type Group = { subject: string; title: string; entries: LedgerEntry[]; loop: boolean };

/** Entries grouped by issue or merge request, in the order each one started. A group is part
 * of the agent loop when an agent was started or committed in it; those open by default. */
export function groupEntries(entries: LedgerEntry[]): Group[] {
  const groups = new Map<string, Group>();
  for (const e of entries) {
    // The release job and the published release (subject: the tag) form one group.
    const key = e.kind === "published" ? "release" : e.subject;
    const g = groups.get(key) ?? { subject: key, title: "", entries: [], loop: false };
    if (e.kind === "mr-opened" || e.kind === "issue-opened") g.title = e.summary;
    if (e.kind === "published" || (e.kind === "job" && e.subject === "release")) {
      g.title = "Release pipeline";
    }
    if (e.kind === "agent-started" || (e.kind === "commits" && e.actor_type === "agent")) {
      g.loop = true;
    }
    g.entries.push(e);
    groups.set(key, g);
  }
  return [...groups.values()];
}

export function LedgerView({ version }: { version: string }) {
  const query = useQuery({
    queryKey: queryKeys.ledger(version),
    queryFn: () => api.getLedger(version),
    staleTime: 60 * 60 * 1000,
  });
  if (query.isPending) {
    return (
      <div className="space-y-4" role="status" aria-busy="true" aria-label="Loading the ledger">
        <Skeleton className="h-40 w-full" />
        <Skeleton className="h-96 w-full" />
      </div>
    );
  }
  if (query.isError || !query.data) {
    return (
      <div role="alert" className="rounded-md border border-border bg-card p-6">
        <p className="font-medium">No approval ledger for v{version}.</p>
        <p className="mt-1 text-sm text-muted-foreground">
          Ledgers exist for published releases; the API may also be waking up.
        </p>
      </div>
    );
  }
  return <LedgerDetail ledger={query.data} />;
}

export function LedgerDetail({ ledger }: { ledger: Ledger }) {
  const [filter, setFilter] = useState<Filter>("all");
  const groups = useMemo(() => groupEntries(ledger.entries), [ledger.entries]);
  const loops = groups.filter((g) => g.loop).length;
  // Two examples open; the rest one click away (all of them open made a page of 15,000 words).
  const openLoops = useMemo(
    () =>
      new Set(
        groups
          .filter((g) => g.loop)
          .slice(0, 2)
          .map((g) => g.subject),
      ),
    [groups],
  );

  return (
    <div className="space-y-12">
      <FadeIn>
        <div className="rounded-md border border-border bg-card p-5">
          <div className="flex flex-wrap items-center gap-2">
            <Badge variant={ledger.ok ? "success" : "danger"}>
              {ledger.ok ? "Every rule holds" : "A rule is broken"}
            </Badge>
            <ChainBadge intact={ledger.chain_intact} />
          </div>
          <RuleList rules={ledger.rules} className="mt-4" />
          <p className="mt-4 text-sm text-muted-foreground">
            {ledger.counts.merge_requests} merge requests since{" "}
            {ledger.previous_tag ?? "the project moved to GitLab"}, up to commit{" "}
            <code className="font-mono text-xs">{ledger.commit.slice(0, 12)}</code>. Science owners:{" "}
            {ledger.science_owners.map((o) => `@${o}`).join(", ")}. {loops} issues and merge
            requests involved an agent; they are open below.
          </p>
          <p className="mt-2 font-mono text-2xs text-muted-foreground">
            <span className="break-all">head {ledger.head}</span>{" "}
            <span className="whitespace-nowrap">· read from GitLab {utc(ledger.built_at)}</span>
          </p>
        </div>
      </FadeIn>

      <section aria-labelledby="steps-heading">
        <div className="flex flex-wrap items-end justify-between gap-3">
          <h2 id="steps-heading" className="text-2xl font-semibold tracking-tight">
            Every step
          </h2>
          <div role="group" aria-label="Show entries by" className="flex gap-1">
            {FILTERS.map((f) => (
              <button
                key={f.id}
                type="button"
                aria-pressed={filter === f.id}
                onClick={() => setFilter(f.id)}
                className={cn(
                  "rounded-md border border-border px-3 py-1 text-sm focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-hidden",
                  filter === f.id ? "bg-foreground text-background" : "hover:bg-surface-2",
                )}
              >
                {f.label}
              </button>
            ))}
          </div>
        </div>
        <p className="mt-2 max-w-2xl text-sm text-muted-foreground">
          The first two loops an agent took part in are open as examples; open any other to see its
          steps.
        </p>
        <div className="space-y-2 mt-4">
          {groups.map((group) => (
            <GroupBlock
              key={group.subject}
              group={group}
              filter={filter}
              open={group.loop && openLoops.has(group.subject)}
            />
          ))}
        </div>
      </section>

      <section aria-labelledby="check-heading">
        <h2 id="check-heading" className="text-2xl font-semibold tracking-tight">
          Check it yourself
        </h2>
        <p className="mt-2 max-w-2xl text-muted-foreground">
          Each entry names the GitLab API path it was read from and holds a SHA-256 of what was
          read; each hash also covers the one before it, so changing or removing any entry breaks
          every hash after it. The verifier reads every object from GitLab again, compares it, and
          reports anything from before the ledger was built that is missing from it. The ledger
          shows what GitLab records: the daily Upstream Watch pipeline files its evidence issues
          with the project owner&apos;s token, so GitLab lists the owner as their author.
        </p>
        <pre
          tabIndex={0}
          aria-label="Command to verify the ledger"
          className="mt-4 overflow-x-auto rounded-md border border-border bg-surface-1 p-4 font-mono text-xs"
        >
          <code>{`python ci/approval_ledger.py verify ${ledgerFile(ledger.version)}`}</code>
        </pre>
      </section>
    </div>
  );
}

function GroupBlock({ group, filter, open }: { group: Group; filter: Filter; open: boolean }) {
  const shown = group.entries.filter((e) => filter === "all" || e.actor_type === filter);
  if (shown.length === 0) return null;
  const agents = group.entries.filter((e) => e.actor_type === "agent").length;
  return (
    <details open={open} className="group rounded-md border border-border bg-card">
      <summary className="flex cursor-pointer list-none flex-wrap items-baseline gap-x-3 gap-y-1 p-4 focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-hidden">
        <span className="font-mono text-sm">
          {group.subject === "release" ? "Release" : formatRef(group.subject)}
        </span>
        <span className="min-w-0 flex-1 font-medium">
          {group.title || formatRef(group.subject)}
        </span>
        <span className="text-2xs text-muted-foreground">
          {group.entries.length} entries{agents ? `, ${agents} by agents` : ""}
        </span>
      </summary>
      <ol className="divide-y divide-border border-t border-border">
        {shown.map((e) => (
          <EntryRow key={e.api} entry={e} />
        ))}
      </ol>
    </details>
  );
}

function EntryRow({ entry }: { entry: LedgerEntry }) {
  const agent = entry.actor_type === "agent";
  const Icon = agent ? Bot : UserRound;
  const what = entry.kind === "job" && entry.job ? entry.job : KIND[entry.kind];
  return (
    <li className="grid grid-cols-1 gap-1 p-3 text-sm sm:grid-cols-[9.5rem_11rem_1fr] sm:gap-3">
      <time dateTime={entry.at} className="font-mono text-2xs text-muted-foreground">
        {utc(entry.at)}
      </time>
      <span className="flex min-w-0 items-center gap-1.5">
        <Icon
          className={cn(
            "h-3.5 w-3.5 shrink-0",
            agent ? "text-aqua-700 dark:text-aqua-400" : "text-foreground",
          )}
          aria-hidden
        />
        <span className="truncate" title={entry.actor}>
          <span className="sr-only">{agent ? "Agent " : "Person "}</span>
          {entry.kind === "agent-started" && entry.agent
            ? entry.agent
            : agent && entry.kind !== "commits"
              ? agentName(entry.actor)
              : entry.actor}
        </span>
      </span>
      <span className="min-w-0">
        <span className="font-medium">{what}</span>
        {entry.summary && entry.kind !== "agent-started" ? (
          <span className="text-muted-foreground"> · {entry.summary}</span>
        ) : null}{" "}
        <a
          href={entry.url}
          target="_blank"
          rel="noreferrer"
          className="inline-flex items-center gap-0.5 text-2xs text-muted-foreground underline-offset-4 hover:underline"
        >
          GitLab
          <ExternalLink className="h-3 w-3" aria-hidden />
          <span className="sr-only">(opens in a new tab)</span>
        </a>
        <span className="mt-0.5 block font-mono text-2xs text-muted-foreground" title={entry.api}>
          sha256 {entry.sha256.slice(0, 12)} · chain {entry.chain.slice(0, 12)}
        </span>
      </span>
    </li>
  );
}
