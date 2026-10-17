"use client";

import { useQuery } from "@tanstack/react-query";
import {
  CheckCircle2,
  CircleAlert,
  ExternalLink,
  History,
  ShieldAlert,
  ShieldCheck,
  ShieldX,
  XCircle,
} from "lucide-react";

import { AnimatedNumber } from "@/components/motion/animated-number";
import { FadeIn } from "@/components/motion/fade-in";
import { Stagger, StaggerItem } from "@/components/motion/stagger";
import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import { ApprovalsSection } from "@/components/verified/approvals";
import { FootprintDigestSection } from "@/components/verified/footprint-digest";
import { LabTruthSection, OutOfSampleSection } from "@/components/verified/lab-truth";
import { api } from "@/lib/api-client";
import type {
  EarthTruthStatus,
  InvariantCheck,
  ReferenceSite,
  Restatement,
  VerifiedReport,
} from "@/lib/api-types";
import { queryKeys } from "@/lib/query-keys";
import { cn } from "@/lib/utils";

const STAC_ITEM =
  "https://planetarycomputer.microsoft.com/api/stac/v1/collections/sentinel-2-l2a/items/";

/** Plain-language names for the physics checks (the API keeps the machine names). */
export const CHECK_LABELS: Record<string, string> = {
  dark_water_nir_p10: "Clear water is dark in near-infrared",
  water_swir_p50: "Water is dark in shortwave infrared",
  reflectance_in_range: "Reflectance stays physically possible",
  land_control_not_water: "Land is never mistaken for water",
  cross_baseline_nir_p10: "Same lake reads the same across ESA processing versions",
};

const KIND_LABELS: Record<string, string> = {
  water: "Lake",
  river: "River",
  land: "Land control",
  urban: "Urban control",
};

export function VerifiedView() {
  const query = useQuery({
    queryKey: queryKeys.verified,
    queryFn: api.getVerified,
    staleTime: 5 * 60 * 1000,
  });

  if (query.isPending) return <VerifiedSkeleton />;
  if (query.isError || !query.data) {
    return (
      <div role="alert" className="rounded-md border border-border bg-card p-6">
        <p className="font-medium">The verification service did not answer.</p>
        <p className="mt-1 text-sm text-muted-foreground">
          The API may be waking up. Try again in a few seconds.
        </p>
        <button
          type="button"
          onClick={() => query.refetch()}
          className="mt-4 rounded-md border border-border px-3 py-1.5 text-sm hover:bg-surface-2 focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-hidden"
        >
          Retry
        </button>
      </div>
    );
  }
  return <VerifiedReportView report={query.data} />;
}

export function VerifiedReportView({ report }: { report: VerifiedReport }) {
  const run = report.earth_truth;
  const checks = [...run.sites.flatMap((s) => s.invariants), ...run.cross_baseline];
  const passed = checks.filter((c) => c.passed).length;
  const reasons = [...new Set(checks.filter((c) => c.known && c.reason).map((c) => c.reason))];

  return (
    <div className="space-y-16">
      <FadeIn>
        <StatusBanner status={run.status} reasons={reasons as string[]} run={run} />
      </FadeIn>

      <FadeIn>
        <dl className="grid grid-cols-2 gap-px overflow-hidden rounded-md border border-border bg-border sm:grid-cols-4">
          <Stat label="Real reference scenes" value={run.summary.sites} />
          <Stat label="Physics checks passing" value={passed} suffix={` / ${checks.length}`} />
          <Stat label="Known, tracked issues" value={run.summary.known_violations.length} />
          <Stat label="Unexpected score changes" value={run.summary.sites_with_regressions} />
        </dl>
        <p className="mt-3 font-mono text-2xs text-muted-foreground">
          Science v{report.build.science_version} · build {report.build.version}
          {report.build.revision ? ` (${report.build.revision.slice(0, 8)})` : ""} · checked{" "}
          {new Date(run.checked_at).toLocaleString()} in {Math.round(run.runtime_ms)} ms
        </p>
      </FadeIn>

      <section aria-labelledby="scenes-heading">
        <FadeIn>
          <h2 id="scenes-heading" className="font-display text-2xl tracking-tight">
            Reference scenes
          </h2>
          <p className="mt-2 max-w-2xl text-muted-foreground">
            Real Sentinel-2 scenes from four continents, frozen with checksums: lakes, a river, and
            land and city controls that must never look like water. The production code scores each
            one exactly as it would score yours.
          </p>
        </FadeIn>
        <Stagger className="mt-6 grid grid-cols-1 gap-4 md:grid-cols-2">
          {run.sites.map((site) => (
            <StaggerItem key={site.id}>
              <SiteCard site={site} />
            </StaggerItem>
          ))}
        </Stagger>
        {run.cross_baseline.length > 0 ? (
          <FadeIn>
            <div className="mt-4 rounded-md border border-border bg-card p-5">
              <p className="font-mono text-2xs tracking-wider text-muted-foreground uppercase">
                Continuity check
              </p>
              <ul className="space-y-2 mt-2">
                {run.cross_baseline.map((check) => (
                  <CheckRow key={check.name} check={check} />
                ))}
              </ul>
            </div>
          </FadeIn>
        ) : null}
      </section>

      {report.lab_truth ? <LabTruthSection lab={report.lab_truth} /> : null}

      {report.lab_truth_out_of_sample ? (
        <OutOfSampleSection lab={report.lab_truth_out_of_sample} />
      ) : null}

      <section aria-labelledby="restatements-heading">
        <FadeIn>
          <h2 id="restatements-heading" className="font-display text-2xl tracking-tight">
            Restatements
          </h2>
          <p className="mt-2 max-w-2xl text-muted-foreground">
            When a science fix changes a published score, we re-score every past assessment and list
            each change here, with the old and new values and the reason.
          </p>
        </FadeIn>
        <FadeIn>
          <RestatementLog total={report.restatements.total} rows={report.restatements.latest} />
        </FadeIn>
      </section>

      {report.approvals.length > 0 ? <ApprovalsSection ledgers={report.approvals} /> : null}

      {report.footprint ? <FootprintDigestSection digest={report.footprint} /> : null}

      <section aria-labelledby="how-heading">
        <FadeIn>
          <h2 id="how-heading" className="font-display text-2xl tracking-tight">
            How the checks work
          </h2>
        </FadeIn>
        <Stagger className="mt-6 grid grid-cols-1 gap-4 md:grid-cols-3">
          {HOW.map((item, i) => (
            <StaggerItem key={item.title}>
              <div className="h-full rounded-md border border-border bg-card p-5">
                <p className="font-mono text-2xs text-muted-foreground">0{i + 1}</p>
                <h3 className="mt-1 font-medium">{item.title}</h3>
                <p className="mt-2 text-sm text-muted-foreground">{item.body}</p>
              </div>
            </StaggerItem>
          ))}
        </Stagger>
      </section>

      <section aria-labelledby="sources-heading">
        <FadeIn>
          <h2 id="sources-heading" className="font-display text-2xl tracking-tight">
            Data and licences
          </h2>
          <ul className="mt-6 divide-y divide-border rounded-md border border-border bg-card">
            {report.sources.map((source) => (
              <li
                key={source.name}
                className="grid grid-cols-1 gap-1 p-4 sm:grid-cols-[1fr_1.4fr_1fr] sm:gap-4"
              >
                <a
                  href={source.url}
                  target="_blank"
                  rel="noreferrer"
                  className="inline-flex items-center gap-1 font-medium underline-offset-4 hover:underline"
                >
                  {source.name}
                  <ExternalLink className="h-3 w-3" aria-hidden />
                  <span className="sr-only">(opens in a new tab)</span>
                </a>
                <span className="text-sm text-muted-foreground">{source.role}</span>
                <span className="text-sm text-muted-foreground">{source.licence}</span>
              </li>
            ))}
          </ul>
        </FadeIn>
      </section>
    </div>
  );
}

const HOW = [
  {
    title: "Real scenes, frozen",
    body: "Each reference scene is a small cut of a real Sentinel-2 image, stored with its catalogue record and a SHA-256 checksum, so every build is tested on exactly the same pixels.",
  },
  {
    title: "Physics, not opinions",
    body: "Clear water must be dark in the infrared, land must not read as water, reflectance must stay physical. A reviewer cannot argue with these, and neither can a model.",
  },
  {
    title: "Governed changes",
    body: "Any change that moves a public score needs a human science sign-off, a new science version and a restatement of every affected past assessment.",
  },
];

const STATUS: Record<
  EarthTruthStatus,
  { title: string; tone: string; icon: typeof ShieldCheck; lead: string }
> = {
  pass: {
    title: "All physics checks pass",
    tone: "border-risk-low/40 bg-risk-low/10",
    icon: ShieldCheck,
    lead: "Every reference scene behaves as physics says it must, and no published score moved unexpectedly.",
  },
  known: {
    title: "Known issues, tracked and being fixed",
    tone: "border-risk-medium/40 bg-risk-medium/10",
    icon: ShieldAlert,
    lead: "Some checks fail for a reason we have found and published. Nothing new has broken, and the list of known issues can only shrink without a human decision.",
  },
  moved: {
    title: "Physics holds; published scores moved",
    tone: "border-risk-medium/40 bg-risk-medium/10",
    icon: ShieldAlert,
    lead: "Every physics check passes, but some reference scores differ from the approved ones. That is expected while a reviewed science change waits for its sign-off, and such a build is not released until the new values are approved.",
  },
  fail: {
    title: "A new problem was found",
    tone: "border-risk-high/40 bg-risk-high/10",
    icon: ShieldX,
    lead: "A physics check failed that is not on the known list. This build would not be released.",
  },
};

function StatusBanner({
  status,
  reasons,
  run,
}: {
  status: EarthTruthStatus;
  reasons: string[];
  run: VerifiedReport["earth_truth"];
}) {
  const s = STATUS[status];
  const Icon = s.icon;
  return (
    <section role="status" aria-live="polite" className={cn("rounded-md border p-6", s.tone)}>
      <div className="flex items-start gap-4">
        <Icon className="mt-0.5 h-7 w-7 shrink-0" aria-hidden />
        <div>
          <h2 className="font-display text-2xl tracking-tight">{s.title}</h2>
          <p className="mt-1 max-w-2xl text-foreground/85">{s.lead}</p>
          {status !== "pass" && reasons.length > 0 ? (
            <div className="mt-4">
              <p className="font-mono text-2xs tracking-wider text-muted-foreground uppercase">
                What we found
              </p>
              <ul className="space-y-1 mt-1 list-disc pl-5 text-sm text-foreground/85">
                {reasons.map((r) => (
                  <li key={r}>{r}</li>
                ))}
              </ul>
            </div>
          ) : null}
          {run.summary.resolved_known_violations.length > 0 ? (
            <p className="mt-3 text-sm">
              {run.summary.resolved_known_violations.length} known issue(s) now pass and are waiting
              for a human to close them.
            </p>
          ) : null}
        </div>
      </div>
    </section>
  );
}

function Stat({ label, value, suffix }: { label: string; value: number; suffix?: string }) {
  return (
    <div className="bg-card p-4">
      <dt className="text-xs text-muted-foreground">{label}</dt>
      <dd className="mt-1 font-display text-3xl tracking-tight tabular-nums">
        <AnimatedNumber value={value} format={(n) => Math.round(n).toString()} />
        {suffix ? <span className="text-lg text-muted-foreground">{suffix}</span> : null}
      </dd>
    </div>
  );
}

function SiteCard({ site }: { site: ReferenceSite }) {
  const failing = site.invariants.filter((c) => !c.passed);
  const tone = failing.some((c) => !c.known)
    ? "danger"
    : failing.length > 0
      ? "warning"
      : "success";
  return (
    <article className="h-full rounded-md border border-border bg-card p-5">
      <div className="flex items-start justify-between gap-3">
        <div>
          <h3 className="leading-snug font-medium">{site.name}</h3>
          <p className="mt-0.5 font-mono text-2xs text-muted-foreground">
            {site.lat.toFixed(3)}°, {site.lon.toFixed(3)}° · ESA baseline{" "}
            {site.processing_baseline ?? "n/a"}
          </p>
        </div>
        <Badge variant={tone}>
          {tone === "success" ? "passes" : tone === "warning" ? "known issue" : "new failure"}
        </Badge>
      </div>
      <div className="mt-3 flex flex-wrap gap-2 text-xs">
        <Badge variant="outline">{KIND_LABELS[site.kind] ?? site.kind}</Badge>
        {site.score !== null ? (
          <Badge variant="muted">
            score {site.score.toFixed(1)} · {site.level}
          </Badge>
        ) : null}
        {site.water_fraction !== null ? (
          <Badge variant="muted">water {Math.round(site.water_fraction * 100)}%</Badge>
        ) : null}
      </div>
      <ul className="space-y-2 mt-4">
        {site.invariants.map((check) => (
          <CheckRow key={check.name} check={check} />
        ))}
        {site.regressions.map((r) => (
          <li key={r} className="flex gap-2 text-sm text-risk-high">
            <XCircle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden />
            <span>Unexpected change: {r}</span>
          </li>
        ))}
      </ul>
      <a
        href={`${STAC_ITEM}${site.item_id}`}
        target="_blank"
        rel="noreferrer"
        className="mt-4 inline-flex max-w-full items-center gap-1 font-mono text-2xs text-muted-foreground underline-offset-4 hover:text-foreground hover:underline"
      >
        <span className="min-w-0 break-all">{site.item_id}</span>
        <ExternalLink className="h-3 w-3 shrink-0" aria-hidden />
        <span className="sr-only">Open the scene's catalogue record in a new tab</span>
      </a>
    </article>
  );
}

function CheckRow({ check }: { check: InvariantCheck }) {
  const label = CHECK_LABELS[check.name] ?? check.name;
  const skipped = check.detail.startsWith("skipped");
  const Icon = check.passed ? CheckCircle2 : check.known ? CircleAlert : XCircle;
  const state = skipped
    ? "not applicable"
    : check.passed
      ? "passes"
      : check.known
        ? "known issue"
        : "fails";
  return (
    <li className="flex gap-2 text-sm">
      <Icon
        className={cn(
          "mt-0.5 h-4 w-4 shrink-0",
          check.passed
            ? "text-risk-low-fg dark:text-risk-low"
            : check.known
              ? "text-risk-medium-fg dark:text-risk-medium"
              : "text-risk-high",
        )}
        aria-hidden
      />
      <span>
        <span className={cn(skipped && "text-muted-foreground")}>{label}</span>
        <span className="sr-only">: {state}</span>
        {!check.passed && check.value !== null && check.threshold !== null ? (
          <span className="block font-mono text-2xs text-muted-foreground">
            measured {check.value.toFixed(3)} · limit {check.threshold.toFixed(3)}
          </span>
        ) : null}
      </span>
    </li>
  );
}

function RestatementLog({ total, rows }: { total: number; rows: Restatement[] }) {
  if (total === 0) {
    return (
      <div className="mt-6 flex items-start gap-3 rounded-md border border-dashed border-border p-6 text-muted-foreground">
        <History className="mt-0.5 h-5 w-5 shrink-0" aria-hidden />
        <p>
          No assessment has been restated yet. The first restatement will appear here as soon as a
          science fix that moves public scores is released.
        </p>
      </div>
    );
  }
  return (
    <div className="mt-6 overflow-x-auto rounded-md border border-border">
      <table className="w-full min-w-[560px] text-sm">
        <caption className="sr-only">Latest restated assessments</caption>
        <thead className="bg-surface-1 text-left text-xs text-muted-foreground">
          <tr>
            <th scope="col" className="px-4 py-2 font-medium">
              When
            </th>
            <th scope="col" className="px-4 py-2 font-medium">
              Science
            </th>
            <th scope="col" className="px-4 py-2 font-medium">
              Score
            </th>
            <th scope="col" className="px-4 py-2 font-medium">
              Level
            </th>
            <th scope="col" className="px-4 py-2 font-medium">
              Why
            </th>
          </tr>
        </thead>
        <tbody className="divide-y divide-border">
          {rows.map((r) => (
            <tr key={r.id}>
              <td className="px-4 py-2 font-mono text-xs">
                {new Date(r.created_at).toLocaleDateString()}
              </td>
              <td className="px-4 py-2 font-mono text-xs">
                v{r.from_version} → v{r.to_version}
              </td>
              <td className="px-4 py-2 tabular-nums">
                {(r.old_score * 100).toFixed(1)} → {(r.new_score * 100).toFixed(1)}
              </td>
              <td className="px-4 py-2">
                {r.old_level} → {r.new_level}
              </td>
              <td className="px-4 py-2 text-muted-foreground">{r.reason}</td>
            </tr>
          ))}
        </tbody>
      </table>
      {total > rows.length ? (
        <p className="border-t border-border px-4 py-2 text-xs text-muted-foreground">
          Showing the latest {rows.length} of {total}.
        </p>
      ) : null}
    </div>
  );
}

function VerifiedSkeleton() {
  return (
    <div className="space-y-6" role="status" aria-busy="true" aria-label="Running the checks">
      <Skeleton className="h-36 w-full" />
      <Skeleton className="h-24 w-full" />
      <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
        {Array.from({ length: 4 }, (_, i) => (
          <Skeleton key={i} className="h-56 w-full" />
        ))}
      </div>
    </div>
  );
}
