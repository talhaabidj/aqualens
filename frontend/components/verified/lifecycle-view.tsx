"use client";

import { useQuery } from "@tanstack/react-query";
import { AlertTriangle, ArrowUpRight, CheckCircle2, CircleDashed } from "lucide-react";
import type { ComponentType } from "react";

import {
  GlyphAgents,
  GlyphApproval,
  GlyphFootprint,
  GlyphGauge,
  GlyphKey,
  GlyphOpenData,
  GlyphSatelliteImage,
  GlyphSelfCheck,
  GlyphUtility,
} from "@/components/art/glyphs";
import { FadeIn } from "@/components/motion/fade-in";
import { WakingNote } from "@/components/ui/waking-note";
import { api, BackendError } from "@/lib/api-client";
import type { LifecycleReport, LifecycleStageReport } from "@/lib/api-types";
import { queryKeys } from "@/lib/query-keys";
import { cn } from "@/lib/utils";

/** GitLab's nine stages, in its order, with what each means for this service. */
export const STAGE_NAMES: {
  id: string;
  name: string;
  about: string;
  Glyph: ComponentType<{ className?: string }>;
}[] = [
  {
    id: "plan",
    name: "Plan",
    about: "What the world changed overnight",
    Glyph: GlyphSatelliteImage,
  },
  {
    id: "create",
    name: "Create",
    about: "What the agents wrote, on whose go-ahead",
    Glyph: GlyphAgents,
  },
  {
    id: "verify",
    name: "Verify",
    about: "The science against real scenes and lab samples",
    Glyph: GlyphSelfCheck,
  },
  {
    id: "package",
    name: "Package",
    about: "Images, SBOMs and the evidence bundle",
    Glyph: GlyphOpenData,
  },
  {
    id: "secure",
    name: "Secure",
    about: "What the scanners found and who decided",
    Glyph: GlyphKey,
  },
  {
    id: "release",
    name: "Release",
    about: "The last release and its approval ledger",
    Glyph: GlyphApproval,
  },
  { id: "configure", name: "Configure", about: "The cloud deployment", Glyph: GlyphUtility },
  {
    id: "monitor",
    name: "Monitor",
    about: "Staging, production and the data provider",
    Glyph: GlyphGauge,
  },
  {
    id: "govern",
    name: "Govern",
    about: "The guards, and the checks on the guards",
    Glyph: GlyphFootprint,
  },
];

const RESULT_ICON = { ok: CheckCircle2, warn: AlertTriangle, none: CircleDashed } as const;
const RESULT_TONE = {
  ok: "text-risk-low-fg dark:text-risk-low",
  warn: "text-risk-medium-fg dark:text-risk-medium",
  none: "text-muted-foreground",
} as const;
const RESULT_WORD = { ok: "holds", warn: "needs a look", none: "not run yet" } as const;

/** "25 Oct" from an ISO time; "not yet" without one. */
export function utcDay(at: string | null | undefined): string {
  if (!at) return "not yet";
  const d = new Date(at);
  if (Number.isNaN(d.getTime())) return "not yet";
  return d.toLocaleDateString("en-GB", { day: "numeric", month: "short", timeZone: "UTC" });
}

/** "25 Oct 06:00 UTC" from an ISO time; "not yet" without one. */
export function utcWhen(at: string | null | undefined): string {
  const day = utcDay(at);
  if (day === "not yet") return day;
  return `${day} ${new Date(at as string).toISOString().slice(11, 16)} UTC`;
}

/** The one-line status strip: main, the last release, production, what waits for a person. */
export function stripParts(report: LifecycleReport): string[] {
  const parts: string[] = [];
  const main = report.main;
  if (main.status === "success") {
    parts.push(`main green${main.green_since ? ` since ${utcWhen(main.green_since)}` : ""}`);
  } else if (main.status === "failed") {
    parts.push("main is failing");
  } else {
    parts.push("main: no finished pipeline read");
  }
  if (report.release) {
    parts.push(
      `last release v${report.release.version}, ${utcDay(report.release.built_at)}, ${report.release.ok ? "every ledger rule holds" : "a ledger rule is broken"}`,
    );
  } else {
    parts.push("no release yet");
  }
  parts.push(report.production.deployed ? "production deployed" : "production: not deployed");
  const n = report.inbox.items.length;
  parts.push(
    n === 0
      ? "nothing waits for a person"
      : `${n} ${n === 1 ? "item waits" : "items wait"} for a person`,
  );
  return parts;
}

function StageCard({ stage }: { stage: LifecycleStageReport }) {
  const meta = STAGE_NAMES.find((s) => s.id === stage.id);
  const Icon = RESULT_ICON[stage.result];
  const Glyph = meta?.Glyph ?? GlyphOpenData;
  return (
    <section
      aria-labelledby={`stage-${stage.id}`}
      className="flex flex-col rounded-xl border border-border bg-card p-5 shadow-elev-1"
    >
      <div className="flex items-start gap-3">
        <Glyph className="size-9 shrink-0" />
        <div className="min-w-0 flex-1">
          <h3 id={`stage-${stage.id}`} className="leading-tight font-semibold">
            {meta?.name ?? stage.id}
          </h3>
          <p className="text-xs text-muted-foreground">{meta?.about}</p>
        </div>
        <span className={cn("inline-flex items-center gap-1 text-xs", RESULT_TONE[stage.result])}>
          <Icon className="size-4" aria-hidden />
          {RESULT_WORD[stage.result]}
        </span>
      </div>
      <ul className="space-y-1.5 mt-3 text-sm">
        {stage.facts.map((fact) => (
          <li key={fact} className="text-foreground/90">
            {fact}
          </li>
        ))}
      </ul>
      <p className="mt-auto pt-3 text-xs text-muted-foreground">
        Last run {utcWhen(stage.last_run_at)}
        {stage.links.map((l) => (
          <span key={l.url}>
            {" "}
            ·{" "}
            <a
              href={l.url}
              target="_blank"
              rel="noreferrer noopener"
              className="text-primary underline underline-offset-4"
            >
              {l.title}
            </a>
          </span>
        ))}
      </p>
    </section>
  );
}

/** The report, rendered; the page's component fetches it. */
export function LifecycleReportView({ report }: { report: LifecycleReport }) {
  const footprint = report.pipelines_footprint;
  const max = Math.max(...footprint.map((p) => p.sci_g), 0);
  const sorted = [...footprint].sort((a, b) => a.sci_g - b.sci_g);
  const median = sorted.length
    ? sorted.length % 2
      ? sorted[(sorted.length - 1) / 2]!.sci_g
      : (sorted[sorted.length / 2 - 1]!.sci_g + sorted[sorted.length / 2]!.sci_g) / 2
    : null;
  return (
    <div className="space-y-12">
      <FadeIn>
        <p
          className="flex flex-wrap items-center gap-x-3 gap-y-1 rounded-lg border border-border bg-surface-1 px-4 py-3 text-sm"
          aria-label="Status"
        >
          {stripParts(report).map((part, i) => (
            <span key={part} className="inline-flex items-center gap-3">
              {i > 0 ? (
                <span aria-hidden className="text-muted-foreground">
                  ·
                </span>
              ) : null}
              {part}
            </span>
          ))}
        </p>
      </FadeIn>

      <FadeIn>
        <section aria-labelledby="stages-heading">
          <p className="eyebrow">The nine stages</p>
          <h2 id="stages-heading" className="mt-1 text-2xl font-semibold tracking-tight">
            Every stage, its last run and the record it came from
          </h2>
          <p className="mt-2 max-w-2xl text-muted-foreground">
            Each card is built from GitLab&apos;s own records: jobs, artifacts and issues. A stage
            with no record says so.
          </p>
          <div className="mt-6 grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-3">
            {report.stages.map((stage) => (
              <StageCard key={stage.id} stage={stage} />
            ))}
          </div>
        </section>
      </FadeIn>

      <FadeIn>
        <section aria-labelledby="inbox-heading">
          <p className="eyebrow">Go-ahead inbox</p>
          <h2 id="inbox-heading" className="mt-1 text-2xl font-semibold tracking-tight">
            What waits for a person
          </h2>
          {report.inbox.items.length === 0 ? (
            <p className="mt-2 text-muted-foreground">Nothing waits for a person right now.</p>
          ) : (
            <ul className="mt-4 divide-y divide-border rounded-xl border border-border bg-card">
              {report.inbox.items.map((item) => (
                <li
                  key={`${item.ref}-${item.title}`}
                  className="grid gap-1 p-4 text-sm sm:grid-cols-[8rem_1fr_1fr]"
                >
                  <span className="text-muted-foreground">{item.kind}</span>
                  <span>
                    {item.url ? (
                      <a
                        href={item.url}
                        target="_blank"
                        rel="noreferrer noopener"
                        className="font-medium text-primary underline underline-offset-4"
                      >
                        {item.ref}
                      </a>
                    ) : (
                      <span className="font-medium">{item.ref}</span>
                    )}{" "}
                    {item.title}
                  </span>
                  <span className="text-muted-foreground">{item.next}</span>
                </li>
              ))}
            </ul>
          )}
          {report.inbox.url ? (
            <a
              href={report.inbox.url}
              target="_blank"
              rel="noreferrer noopener"
              className="mt-3 inline-flex items-center gap-1 text-sm text-primary underline-offset-4 hover:underline"
            >
              The inbox on GitLab <ArrowUpRight className="size-3.5" aria-hidden />
            </a>
          ) : null}
        </section>
      </FadeIn>

      <FadeIn>
        <section aria-labelledby="incidents-heading">
          <p className="eyebrow">On record</p>
          <h2 id="incidents-heading" className="mt-1 text-2xl font-semibold tracking-tight">
            Incidents, and what changed afterwards
          </h2>
          {report.incidents.length === 0 ? (
            <p className="mt-2 text-muted-foreground">No incident on record.</p>
          ) : (
            <ol className="space-y-3 mt-4">
              {report.incidents.map((inc) => (
                <li
                  key={`${inc.when}-${inc.what}`}
                  className="rounded-xl border border-border bg-card p-4 text-sm"
                >
                  <p className="text-xs text-muted-foreground">{inc.when}</p>
                  <p className="mt-1 font-medium">{inc.what}</p>
                  <dl className="mt-2 grid gap-x-6 gap-y-1 sm:grid-cols-3">
                    <div>
                      <dt className="text-xs text-muted-foreground">Found by</dt>
                      <dd>{inc.found_by}</dd>
                    </div>
                    <div>
                      <dt className="text-xs text-muted-foreground">What was done</dt>
                      <dd>{inc.done}</dd>
                    </div>
                    <div>
                      <dt className="text-xs text-muted-foreground">What changed afterwards</dt>
                      <dd>{inc.changed}</dd>
                    </div>
                  </dl>
                  {inc.links.length ? (
                    <p className="mt-2 text-xs">
                      {inc.links.map((l, i) => (
                        <span key={l.url}>
                          {i > 0 ? " · " : ""}
                          <a
                            href={l.url}
                            target="_blank"
                            rel="noreferrer noopener"
                            className="text-primary underline underline-offset-4"
                          >
                            {l.title}
                          </a>
                        </span>
                      ))}
                    </p>
                  ) : null}
                </li>
              ))}
            </ol>
          )}
        </section>
      </FadeIn>

      <FadeIn>
        <section aria-labelledby="footprint-heading">
          <p className="eyebrow">Footprint</p>
          <h2 id="footprint-heading" className="mt-1 text-2xl font-semibold tracking-tight">
            The last main pipelines, in grams of CO₂e
          </h2>
          {footprint.length === 0 ? (
            <p className="mt-2 text-muted-foreground">No measured pipeline yet.</p>
          ) : (
            <>
              <p className="mt-2 text-muted-foreground">
                {footprint.length} measured {footprint.length === 1 ? "pipeline" : "pipelines"};
                median {median?.toFixed(2)} g per pipeline (SCI, ISO/IEC 21031:2024).
              </p>
              <ol
                className="mt-4 flex h-28 items-end gap-2"
                aria-label={`Carbon per pipeline, newest first: ${footprint.map((p) => `${p.sci_g.toFixed(2)} g`).join(", ")}`}
              >
                {footprint.map((p) => (
                  <li
                    key={`${p.pipeline_id}-${p.finished_at}`}
                    className="flex flex-1 flex-col items-center justify-end"
                    title={`${p.sci_g.toFixed(3)} g, ${utcWhen(p.finished_at)}`}
                  >
                    <a
                      href={p.url ?? undefined}
                      target="_blank"
                      rel="noreferrer noopener"
                      className="w-full rounded-t-sm bg-primary/70 hover:bg-primary"
                      style={{ height: `${max ? Math.max(4, (p.sci_g / max) * 100) : 4}%` }}
                      aria-label={`${p.sci_g.toFixed(2)} g, ${utcWhen(p.finished_at)}`}
                    />
                  </li>
                ))}
              </ol>
            </>
          )}
        </section>
      </FadeIn>

      <p className="text-xs text-muted-foreground">
        Built {utcWhen(report.generated_at)} from GitLab&apos;s records
        {report.job_url ? (
          <>
            {" "}
            by{" "}
            <a
              href={report.job_url}
              target="_blank"
              rel="noreferrer noopener"
              className="underline underline-offset-4"
            >
              the lifecycle-report job
            </a>
          </>
        ) : null}
        .
      </p>
    </div>
  );
}

/** The page's component: fetches the daily report and renders it, or says it is not built yet. */
export function LifecycleView() {
  const query = useQuery({
    queryKey: queryKeys.lifecycle,
    queryFn: api.getLifecycle,
    staleTime: 5 * 60 * 1000,
    retry: (count, error) => !(error instanceof BackendError && error.status === 503) && count < 1,
  });
  if (query.isPending) {
    return (
      <div>
        <p role="status" aria-busy="true" className="text-muted-foreground">
          Loading the lifecycle report
        </p>
        <WakingNote className="mt-2" />
      </div>
    );
  }
  if (query.isError || !query.data) {
    const notBuilt = query.error instanceof BackendError && query.error.status === 503;
    return (
      <p className="text-muted-foreground">
        {notBuilt
          ? "The lifecycle report has not been built yet: the daily job writes it from GitLab's records."
          : "The lifecycle report could not be loaded right now."}
      </p>
    );
  }
  return <LifecycleReportView report={query.data} />;
}
