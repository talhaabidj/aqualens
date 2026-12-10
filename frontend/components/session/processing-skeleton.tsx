"use client";

import { useEffect, useState, type ComponentType } from "react";
import {
  BookOpenText,
  CheckCircle2,
  Gauge,
  Microscope,
  Network,
  Newspaper,
  Satellite,
  Sparkles,
  Waves,
} from "lucide-react";

import { AgentTraceCard } from "@/components/session/agent-trace";
import { Progress } from "@/components/ui/progress";
import type { SessionStatus, UUID } from "@/lib/api-types";
import { cn } from "@/lib/utils";

type PipelineStage = {
  key: "fetch" | "indices" | "risk" | "summary";
  /** What is happening, in the words of someone who has never heard of a spectral index. */
  label: string;
  icon: ComponentType<{ className?: string }>;
};

// The four steps a visitor sees while an assessment runs (QA doc 28: the old view named the
// pipeline in monospace capitals and kept saying "Step 1 of 2" while the agents wrote).
const STAGES: PipelineStage[] = [
  { key: "fetch", label: "Finding a clear photo of the water", icon: Satellite },
  { key: "indices", label: "Measuring the water", icon: Waves },
  { key: "risk", label: "Checking for algae and mud", icon: Gauge },
  { key: "summary", label: "Writing your summary", icon: Sparkles },
];

function detectStage(status: SessionStatus, message: string | null | undefined): number {
  if (status === "complete" || status === "failed") return 4;
  const m = (message ?? "").toLowerCase();
  if (
    /coordinator|scout|historian|analyst|reporter|agent|report|hand(ing)? ?over|handoff|explanation/.test(
      m,
    )
  )
    return 3;
  if (m.includes("scoring")) return 2;
  if (m.includes("indices")) return 1;
  return 0;
}

function progressFor(stageIndex: number): number {
  return [10, 38, 62, 85, 100][stageIndex] ?? 10;
}

/** The backend's step names, as a person would say them. */
const FRIENDLY: [RegExp, string][] = [
  [/^fetching imagery/i, "Finding the newest clear satellite photo of the water…"],
  [/^computing indices/i, "Measuring the colour of the water…"],
  [/^scoring/i, "Checking for algae and mud…"],
  [/^nothing changed/i, "Nothing changed since the last check; reusing its summary…"],
  [/budget/i, "Writing the standard summary…"],
  [/^loading/i, "Loading…"],
];

function pipelineHeadline(message: string | null | undefined, stageIndex: number): string {
  const text = message?.trim();
  if (!text) return "Getting started…";
  const known = FRIENDLY.find(([re]) => re.test(text))?.[1];
  if (known) return known;
  // Agent steps and the report: one plain line, the detail is under "Show what the AI is doing".
  if (stageIndex >= 3) return "Writing your summary…";
  return text;
}

type AgentWarmupRow = {
  name: string;
  action: string;
  icon: ComponentType<{ className?: string }>;
  tint: string;
};

// Agent order + colours + action labels match the landing-page
// workflow section and the live AgentTraceCard so the
// warm-up scaffold is the same visual vocabulary.
const AGENT_WARMUP_ROWS: AgentWarmupRow[] = [
  {
    name: "Coordinator",
    action: "plans the workflow",
    icon: Network,
    tint: "text-aqua-700 dark:text-aqua-300",
  },
  {
    name: "Scout",
    action: "picks the satellite scene",
    icon: Satellite,
    tint: "text-sky-700 dark:text-sky-300",
  },
  {
    name: "Historian",
    action: "pulls trends and grounded context",
    icon: BookOpenText,
    tint: "text-amber-700 dark:text-amber-300",
  },
  {
    name: "Analyst",
    action: "writes and self-critiques the brief",
    icon: Microscope,
    tint: "text-violet-700 dark:text-violet-300",
  },
  {
    name: "Reporter",
    action: "writes the citizen summary",
    icon: Newspaper,
    tint: "text-emerald-700 dark:text-emerald-300",
  },
];

function AgentWarmup({ handoffReached }: { handoffReached: boolean }) {
  return (
    <section>
      <p className="text-sm text-muted-foreground">
        {handoffReached
          ? "Five AI agents are starting. They explain the result in plain words; they never change it."
          : "Five AI agents explain the result once the photo has been measured; they never change it."}
      </p>
      <ol className="space-y-2 mt-4">
        {AGENT_WARMUP_ROWS.map((row, i) => {
          const Icon = row.icon;
          const starting = handoffReached && i === 0;
          return (
            <li
              key={row.name}
              className="flex items-center justify-between gap-3 rounded-md border border-border/70 bg-background/30 px-3 py-2 text-sm"
            >
              <span className="flex min-w-0 items-center gap-2.5 text-foreground/90">
                <Icon className={cn("size-4 shrink-0", row.tint)} aria-hidden />
                <span className="truncate">
                  <span className="font-medium">{row.name}</span>{" "}
                  <span className="text-muted-foreground">·</span>{" "}
                  <span className={row.tint}>{row.action}</span>
                </span>
              </span>
              <span className="eyebrow">{starting ? "starting…" : "pending"}</span>
            </li>
          );
        })}
      </ol>
    </section>
  );
}

function AgentSkipped({ waterFraction }: { waterFraction: number | null | undefined }) {
  return (
    <p className="rounded-lg border border-border bg-card p-5 text-sm text-foreground/90">
      There is too little clear water in this photo to judge
      {waterFraction !== null && waterFraction !== undefined
        ? ` (${Math.round(waterFraction * 100)}% of the area is water)`
        : ""}
      , so there is no summary to write for this look.
    </p>
  );
}

export function ProcessingSkeleton({
  status,
  message,
  sessionId,
  waterFraction,
  unscored = false,
}: {
  status: SessionStatus;
  message: string | null;
  sessionId?: UUID;
  waterFraction?: number | null;
  /** Too little clear water to score: the agents do not run. */
  unscored?: boolean;
}) {
  const stageIndex = detectStage(status, message);
  const value = progressFor(stageIndex);
  const handoffReached = stageIndex >= 3;
  const shouldRunAgents = !unscored;
  // The live agent view appears 650 ms after the hand-off, and only while agents run.
  const agentsDue = shouldRunAgents && handoffReached;
  const [revealed, setRevealed] = useState(false);
  if (!agentsDue && revealed) setRevealed(false); // hide at once if the hand-off is undone
  const showAgentLive = agentsDue && revealed;

  useEffect(() => {
    if (!agentsDue) return;
    const timer = window.setTimeout(() => setRevealed(true), 650);
    return () => window.clearTimeout(timer);
  }, [agentsDue]);

  return (
    <div className="space-y-4">
      <section className="rounded-lg border border-border bg-card p-6" aria-live="polite">
        <p className="text-sm text-muted-foreground">
          About a minute. You can leave this page; the result is saved.
        </p>
        <p className="mt-2 text-xl font-semibold tracking-tight">
          {pipelineHeadline(message, stageIndex)}
        </p>
        <Progress className="mt-4" value={value} aria-label="Assessment progress" />
        <ol className="mt-5 grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4">
          {STAGES.map((stage, i) => {
            const done = i < stageIndex;
            const running = i === stageIndex;
            const Icon = stage.icon;
            return (
              <li
                key={stage.key}
                className={cn(
                  "flex items-center gap-3 rounded-md border px-3 py-3 text-sm transition-colors",
                  done
                    ? "border-risk-low/35 bg-risk-low/8 text-foreground"
                    : running
                      ? "border-aqua-400/50 bg-aqua-400/8 text-foreground"
                      : "border-border/70 text-muted-foreground",
                )}
              >
                <span className="relative inline-flex size-8 shrink-0 items-center justify-center rounded-full bg-surface-1">
                  {done ? (
                    <CheckCircle2
                      className="size-5 text-risk-low-fg dark:text-risk-low"
                      aria-hidden
                    />
                  ) : (
                    <Icon
                      className={cn(
                        "size-4",
                        running ? "text-aqua-700 dark:text-aqua-300" : "text-muted-foreground/60",
                      )}
                    />
                  )}
                  {running ? (
                    <span
                      className="absolute inset-0 animate-ping rounded-full bg-aqua-400/25 motion-reduce:hidden"
                      aria-hidden
                    />
                  ) : null}
                </span>
                <span className="leading-snug">
                  {stage.label}
                  <span className="sr-only">
                    {done ? " (done)" : running ? " (in progress)" : " (waiting)"}
                  </span>
                </span>
              </li>
            );
          })}
        </ol>
      </section>

      {!shouldRunAgents ? (
        <AgentSkipped waterFraction={waterFraction} />
      ) : (
        <details className="group rounded-lg border border-border bg-card">
          <summary className="cursor-pointer list-none px-5 py-3 text-sm font-medium text-foreground marker:hidden">
            <span className="inline-flex items-center gap-2">
              <Sparkles className="size-4 text-aqua-700 dark:text-aqua-300" aria-hidden />
              Show what the AI is doing
            </span>
          </summary>
          <div className="border-t border-border p-4">
            {sessionId && showAgentLive ? (
              <AgentTraceCard sessionId={sessionId} sessionStatus={status} />
            ) : (
              <AgentWarmup handoffReached={handoffReached} />
            )}
          </div>
        </details>
      )}
    </div>
  );
}
