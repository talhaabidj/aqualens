import { ArrowUpRight } from "lucide-react";
import type { ComponentType } from "react";

import {
  GlyphAgents,
  GlyphApproval,
  GlyphGauge,
  GlyphKey,
  GlyphOpenData,
  GlyphSatelliteImage,
  GlyphSelfCheck,
  GlyphUtility,
} from "@/components/art/glyphs";
import { FadeIn } from "@/components/motion/fade-in";
import { fmt } from "@/components/session/footprint-card";
import { Disclosure } from "@/components/ui/disclosure";
import { agentName } from "@/components/verified/ledger-view";
import type { AgentFootprint, LifecycleStage, LoopStep, ScienceLoop } from "@/lib/api-types";
import { formatRef } from "@/lib/format";
import { cn } from "@/lib/utils";

const STAGES: { id: LifecycleStage; name: string; Glyph: ComponentType<{ className?: string }> }[] =
  [
    { id: "plan", name: "Plan", Glyph: GlyphSatelliteImage },
    { id: "create", name: "Create", Glyph: GlyphAgents },
    { id: "verify", name: "Verify", Glyph: GlyphSelfCheck },
    { id: "secure", name: "Secure", Glyph: GlyphKey },
    { id: "govern", name: "Govern", Glyph: GlyphApproval },
    { id: "release", name: "Release", Glyph: GlyphOpenData },
    { id: "deploy", name: "Deploy", Glyph: GlyphUtility },
    { id: "monitor", name: "Monitor", Glyph: GlyphGauge },
  ];

/** How long, in words: "35 min", "9.8 h", "2.3 days". */
export function duration(hours: number | null | undefined): string {
  if (hours === null || hours === undefined) return "–";
  if (hours < 1) return `${Math.max(1, Math.round(hours * 60))} min`;
  if (hours < 48) return `${hours.toFixed(1)} h`;
  return `${(hours / 24).toFixed(1)} days`;
}

function when(at: string): string {
  return `${new Date(at).toISOString().slice(5, 16).replace("T", " ")} UTC`;
}

/** What one step was, in a few words: who did it is shown beside it. */
export function stepText(step: LoopStep): string {
  if (step.kind === "agent-started") return `${step.agent ?? "An agent"} started`;
  if (step.kind === "job") return step.summary.replace(/: success$/, " passed");
  if (step.kind === "ready") return "Marked the merge request ready";
  if (step.kind === "review-request") return "Asked for Duo Code Review";
  if (step.kind === "approval") return "Approved the merge request";
  if (step.kind === "merged") return "Merged";
  if (step.kind === "mr-opened") return "Merge request opened";
  if (step.kind === "issue-opened") return `Evidence filed: ${step.summary}`;
  return step.summary;
}

/** "One science fix, from the satellite to the release", or the security equivalent. */
export function loopHeading(loop: Pick<ScienceLoop, "kind">): string {
  return loop.kind === "security"
    ? "One security fix, from the vulnerability report to the merge"
    : "One science fix, from the satellite to the release";
}

/**
 * One fix (science or security) as it travelled through GitLab, read from the release's approval ledger: the
 * lifecycle stages it touched, how long it took, how many go-aheads a person gave and how many
 * agent runs followed, then every step with a link to it in GitLab.
 */
export function LoopTimeline({ loop, others = [] }: { loop: ScienceLoop; others?: ScienceLoop[] }) {
  const touched = new Set(loop.steps.map((s) => s.stage));
  return (
    <section aria-labelledby="loop-heading" className="space-y-6">
      <FadeIn>
        <p className="eyebrow">From the approval ledger</p>
        <h2 id="loop-heading" className="mt-1 text-2xl font-semibold tracking-tight">
          {loopHeading(loop)}
        </h2>
        <p className="mt-2 max-w-2xl text-muted-foreground">
          <a
            href={loop.issue_url ?? loop.mr_url}
            className="text-primary underline underline-offset-4"
          >
            {formatRef(loop.issue ?? loop.mr)}
          </a>{" "}
          to{" "}
          <a href={loop.mr_url} className="text-primary underline underline-offset-4">
            {formatRef(loop.mr)}
          </a>
          : {loop.title}. Agents did the work; a person gave every go-ahead.
        </p>
      </FadeIn>

      <FadeIn>
        <ol
          aria-label="Lifecycle stages this fix went through"
          className="grid grid-cols-4 gap-2 sm:grid-cols-8"
        >
          {STAGES.map(({ id, name, Glyph }) => {
            const on = touched.has(id);
            return (
              <li
                key={id}
                data-touched={on}
                className={cn(
                  "group flex flex-col items-center gap-1.5 rounded-xl border p-2 text-center",
                  on ? "border-border bg-card" : "border-dashed border-border",
                )}
              >
                {/* Only the picture is dimmed: the label keeps a readable contrast. */}
                <Glyph className={cn("size-10", !on && "opacity-40 grayscale")} />
                <span className={cn("text-xs", on ? "font-medium" : "text-muted-foreground")}>
                  {name}
                </span>
                <span className="sr-only">{on ? "touched" : "not yet"}</span>
              </li>
            );
          })}
        </ol>
      </FadeIn>

      <FadeIn>
        <dl className="grid grid-cols-2 gap-px overflow-hidden rounded-2xl border border-border bg-border sm:grid-cols-4">
          <Fact label="from evidence to merge" value={duration(loop.hours_to_merge)} />
          <Fact label="go-aheads by a person" value={String(loop.go_aheads)} />
          <Fact label="agent runs" value={String(loop.agent_runs)} />
          <Fact
            label="from merge to release"
            value={loop.released_at ? duration(loop.hours_to_release) : "not released"}
          />
        </dl>
      </FadeIn>

      {loop.agent_footprint ? (
        <FadeIn>
          <AgentCost cost={loop.agent_footprint} />
        </FadeIn>
      ) : null}

      <FadeIn>
        <Disclosure
          title={`Every step (${loop.steps.length})`}
          summary="Who did what, and when; each step links to it in GitLab."
        >
          <ol className="relative space-y-3 border-s border-border ps-5">
            {loop.steps.map((step, i) => (
              <StepRow key={`${step.at}-${i}`} step={step} />
            ))}
          </ol>
        </Disclosure>
      </FadeIn>

      {others.length ? (
        <FadeIn>
          <div
            className="overflow-x-auto rounded-2xl border border-border"
            tabIndex={0}
            role="region"
            aria-label="Earlier fixes"
          >
            <table className="w-full min-w-[34rem] text-sm">
              <caption className="sr-only">Earlier fixes in this ledger</caption>
              <thead className="bg-surface-1 text-left text-xs text-muted-foreground">
                <tr>
                  <th className="px-3 py-2 font-medium">Earlier fix</th>
                  <th className="px-3 py-2 font-medium">Evidence to merge</th>
                  <th className="px-3 py-2 font-medium">Go-aheads</th>
                  <th className="px-3 py-2 font-medium">Agent runs</th>
                  <th className="px-3 py-2 font-medium">Agents' CO₂e</th>
                </tr>
              </thead>
              <tbody>
                {others.map((o) => (
                  <tr key={o.mr} className="border-t border-border">
                    <td className="px-3 py-2">
                      <a href={o.mr_url} className="text-primary underline underline-offset-4">
                        {formatRef(o.mr)}
                      </a>{" "}
                      {o.kind === "security" ? "Security: " : ""}
                      {o.title}
                    </td>
                    <td className="px-3 py-2 tabular-nums">{duration(o.hours_to_merge)}</td>
                    <td className="px-3 py-2 tabular-nums">{o.go_aheads}</td>
                    <td className="px-3 py-2 tabular-nums">{o.agent_runs}</td>
                    <td className="px-3 py-2 tabular-nums">
                      {o.agent_footprint ? fmt(o.agent_footprint.co2e_g.median, "g") : "—"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </FadeIn>
      ) : null}
    </section>
  );
}

/** "1.2 M": token counts at a glance. */
export function tokens(n: number): string {
  if (n >= 1_000_000) return `${(n / 1_000_000).toFixed(1)} M`;
  if (n >= 1_000) return `${Math.round(n / 1_000)} k`;
  return String(n);
}

/** What this fix's own agents cost (SCI for AI), counted from each session's record. */
export function AgentCost({ cost }: { cost: AgentFootprint }) {
  const t = cost.tokens;
  const all = t.input + t.cache_write + t.cache_read + t.output;
  const cached = all ? Math.round((t.cache_read / all) * 100) : 0;
  return (
    <div className="rounded-2xl border border-border bg-card p-4 text-sm">
      <p className="font-medium">What this fix&apos;s agents cost</p>
      <p className="mt-1 text-muted-foreground">
        <span className="font-semibold text-foreground tabular-nums">
          {fmt(cost.co2e_g.median, "g")} CO₂e
        </span>{" "}
        ({fmt(cost.co2e_g.p5, "g")}–{fmt(cost.co2e_g.p95, "g")}),{" "}
        <span className="tabular-nums">{fmt(cost.energy_wh.median, "Wh")}</span> and{" "}
        <span className="tabular-nums">{fmt(cost.water_ml.median, "mL")}</span> of water, for{" "}
        <span className="tabular-nums">{cost.calls}</span> model calls and{" "}
        <span className="tabular-nums">{tokens(all)}</span> tokens ({cached} % read from cache) in{" "}
        {cost.sessions} of its {cost.of_runs} agent runs. The model calls are{" "}
        {Math.round(cost.model_share * 100)} % of it; the runner the rest.{" "}
        <a
          href="https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens/-/blob/main/docs/green.md#the-lifecycle-agents"
          className="text-primary underline underline-offset-4"
        >
          How it is counted
        </a>
      </p>
    </div>
  );
}

function Fact({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex flex-col bg-card p-4">
      <dt className="text-xs text-muted-foreground">{label}</dt>
      <dd className="order-first text-2xl font-semibold tracking-tight tabular-nums">{value}</dd>
    </div>
  );
}

function StepRow({ step }: { step: LoopStep }) {
  const person = step.actor_type === "person";
  // The account the ledger recorded: a scheduled job files evidence with the owner's token too.
  const who = person ? `@${step.actor}` : (step.agent ?? agentName(step.actor));
  return (
    <li className="relative">
      <span
        aria-hidden
        className={cn(
          "absolute -start-[1.6rem] top-1.5 size-3 rounded-full ring-4 ring-background",
          person ? "bg-primary" : "bg-violet-500",
        )}
      />
      <div className="flex flex-wrap items-baseline gap-x-2 text-xs text-muted-foreground">
        <span className="tabular-nums">{when(step.at)}</span>
        <span
          className={cn(
            "rounded-full px-2 py-0.5 font-medium",
            person
              ? "bg-primary/10 text-primary"
              : "bg-violet-500/10 text-violet-700 dark:text-violet-300",
          )}
        >
          {who}
        </span>
        <span className="capitalize">{step.stage}</span>
      </div>
      <a
        href={step.url}
        className="mt-0.5 inline-flex items-start gap-1 text-sm underline-offset-4 hover:underline"
      >
        <span>{stepText(step)}</span>
        <ArrowUpRight className="mt-0.5 size-3.5 shrink-0 text-muted-foreground" aria-hidden />
      </a>
    </li>
  );
}
