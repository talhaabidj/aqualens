import { ArrowRight, CheckCircle2, Clock, Link2, Link2Off, XCircle } from "lucide-react";
import Link from "next/link";

import { FadeIn } from "@/components/motion/fade-in";
import { Badge } from "@/components/ui/badge";
import type { LedgerRule, LedgerSummary } from "@/lib/api-types";

/** "v1.1.0", or for the work merged since the last release (not released yet) its plain name. */
export function ledgerName(version: string, previousTag?: string | null): string {
  if (version === "unreleased") {
    return previousTag ? `Since ${previousTag}, not released` : "Not released yet";
  }
  return `v${version}`;
}

/** The ledger's file in the repository. */
export function ledgerFile(version: string): string {
  return version === "unreleased"
    ? "backend/ledgers/unreleased.json"
    : `backend/ledgers/v${version}.json`;
}

/** "2026-10-17 06:33 UTC": the same on every screen, like the GitLab objects it points to. */
export function utc(at: string): string {
  return `${new Date(at).toISOString().slice(0, 16).replace("T", " ")} UTC`;
}

/**
 * Who approved each release: the approval ledger (ci/approval_ledger.py) in brief. Agents propose;
 * a person gives every go-ahead; the ledger lists both, read from GitLab and chained by SHA-256.
 */
export function ApprovalsSection({ ledgers }: { ledgers: LedgerSummary[] }) {
  return (
    <section aria-labelledby="approvals-heading">
      <FadeIn>
        <h2 id="approvals-heading" className="text-2xl font-semibold tracking-tight">
          Who approved each release
        </h2>
        <p className="mt-2 max-w-2xl text-muted-foreground">
          Agents investigate, propose fixes and write release notes; a person gives the go-ahead at
          every step. Each release keeps a ledger of both: every decision a person made and every
          step an agent took, read from the GitLab project and chained with SHA-256, so anyone can
          check it against GitLab.
        </p>
      </FadeIn>
      <div className="space-y-4 mt-6">
        {ledgers.map((ledger) => (
          <FadeIn key={ledger.version}>
            <LedgerCard ledger={ledger} />
          </FadeIn>
        ))}
      </div>
    </section>
  );
}

function LedgerCard({ ledger }: { ledger: LedgerSummary }) {
  const c = ledger.counts;
  return (
    <article className="rounded-md border border-border bg-card p-5">
      <div className="flex flex-wrap items-center gap-2">
        <h3 className="text-xl font-semibold tracking-tight">
          {ledgerName(ledger.version, ledger.previous_tag)}
        </h3>
        <Badge variant={ledger.ok ? "success" : "danger"}>
          {ledger.ok ? "Every rule holds" : "A rule is broken"}
        </Badge>
        <ChainBadge intact={ledger.chain_intact} />
      </div>
      <dl className="mt-4 grid grid-cols-2 gap-px overflow-hidden rounded-md border border-border bg-border sm:grid-cols-4">
        <Count label="Merge requests" value={c.merge_requests} />
        <Count label="Entries by people" value={c.person_entries} />
        <Count label="Agent runs" value={c.agents_started} />
        <Count label="Commits by agents" value={c.agent_commits} />
      </dl>
      <RuleList rules={ledger.rules} className="mt-4" />
      <div className="mt-4 flex flex-wrap items-center justify-between gap-3">
        <p className="font-mono text-2xs text-muted-foreground">
          <span className="whitespace-nowrap">head {ledger.head.slice(0, 16)}</span>{" "}
          <span className="whitespace-nowrap">· read from GitLab {utc(ledger.built_at)}</span>
        </p>
        <Link
          href={`/verified/releases/${ledger.version}`}
          className="inline-flex items-center gap-1 text-sm font-medium underline-offset-4 hover:underline focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-hidden"
        >
          {ledger.version === "unreleased"
            ? `Every step ${ledger.previous_tag ? `since ${ledger.previous_tag}` : "not released yet"}`
            : `Every step of v${ledger.version}`}
          <ArrowRight className="h-3.5 w-3.5" aria-hidden />
        </Link>
      </div>
    </article>
  );
}

export function ChainBadge({ intact }: { intact: boolean }) {
  return intact ? (
    <Badge variant="muted">
      <Link2 className="h-3 w-3" aria-hidden />
      Hash chain intact
    </Badge>
  ) : (
    <Badge variant="danger">
      <Link2Off className="h-3 w-3" aria-hidden />
      Hash chain broken
    </Badge>
  );
}

const RULE_ICON = {
  pass: { icon: CheckCircle2, tone: "text-risk-low-fg dark:text-risk-low", label: "Holds" },
  pending: { icon: Clock, tone: "text-muted-foreground", label: "Waiting" },
  fail: { icon: XCircle, tone: "text-risk-high-fg", label: "Broken" },
} as const;

export function RuleList({ rules, className }: { rules: LedgerRule[]; className?: string }) {
  return (
    <ul className={`space-y-2 ${className ?? ""}`}>
      {rules.map((rule) => {
        const { icon: Icon, tone, label } = RULE_ICON[rule.status];
        return (
          <li key={rule.id} className="flex items-start gap-2 text-sm">
            <Icon className={`mt-0.5 h-4 w-4 shrink-0 ${tone}`} aria-hidden />
            <span>
              <span className="sr-only">{label}: </span>
              {rule.text}{" "}
              <span className="text-muted-foreground">
                {rule.status === "pending" ? "(not yet run)" : `(${rule.checked} checked)`}
              </span>
              {rule.failures.length > 0 ? (
                <ul className="mt-1 list-disc pl-5 text-risk-high-fg">
                  {rule.failures.map((f) => (
                    <li key={f}>{f}</li>
                  ))}
                </ul>
              ) : null}
            </span>
          </li>
        );
      })}
    </ul>
  );
}

function Count({ label, value }: { label: string; value: number }) {
  return (
    <div className="bg-card p-3">
      <dt className="text-2xs text-muted-foreground">{label}</dt>
      <dd className="mt-1 text-2xl font-semibold tracking-tight tabular-nums">{value}</dd>
    </div>
  );
}
