"use client";

import { useQuery } from "@tanstack/react-query";
import { useState, type ReactNode } from "react";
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

import { Button } from "@/components/ui/button";
import {
  GlyphAgency,
  GlyphApproval,
  GlyphLab,
  GlyphSatelliteImage,
  GlyphSpectralBands,
} from "@/components/art/glyphs";
import { AnimatedNumber } from "@/components/motion/animated-number";
import { FadeIn } from "@/components/motion/fade-in";
import { Stagger, StaggerItem } from "@/components/motion/stagger";
import { Badge } from "@/components/ui/badge";
import { Disclosure } from "@/components/ui/disclosure";
import { Skeleton } from "@/components/ui/skeleton";
import { WakingNote } from "@/components/ui/waking-note";
import { ApprovalsSection } from "@/components/verified/approvals";
import { LiveChecks } from "@/components/verified/live-checks";
import { LoopTimeline } from "@/components/verified/loop-timeline";
import { FootprintDigestSection } from "@/components/verified/footprint-digest";
import { LabTruthSection, OutOfSampleSection } from "@/components/verified/lab-truth";
import { api } from "@/lib/api-client";
import type {
  EarthTruthStatus,
  InvariantCheck,
  ReferenceSite,
  Restatement,
  SampleFirst,
  VerifiedReport,
} from "@/lib/api-types";
import { formatDate, formatDateTime } from "@/lib/format";
import { formatLatLng } from "@/lib/point";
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

/** Land and city scenes in the reference set: checked so that they never read as water. */
const CONTROL_KINDS = new Set(["land", "urban"]);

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

  if (query.isPending) {
    return (
      <>
        <WakingNote className="mb-4" />
        <VerifiedSkeleton />
      </>
    );
  }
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
  return <VerifiedReportView report={query.data} live={<LiveChecks />} />;
}

export function VerifiedReportView({
  report,
  live,
}: {
  report: VerifiedReport;
  /** The live checks section (it loads its own data). */
  live?: ReactNode;
}) {
  const run = report.earth_truth;
  const checks = [...run.sites.flatMap((s) => s.invariants), ...run.cross_baseline];
  const passed = checks.filter((c) => c.passed).length;
  const reasons = [...new Set(checks.filter((c) => c.known && c.reason).map((c) => c.reason))];
  // The newest release's science fixes, newest first (from its approval ledger).
  const loops = report.approvals[0]?.loops ?? [];

  return (
    <div className="space-y-16">
      <FadeIn>
        <StatusBanner status={run.status} reasons={reasons as string[]} run={run} />
      </FadeIn>

      <FadeIn>
        <dl className="grid grid-cols-2 gap-px overflow-hidden rounded-md border border-border bg-border sm:grid-cols-4">
          <Stat label="Real reference scenes" value={run.summary.sites} />
          <Stat label="Reference checks passing" value={passed} suffix={` / ${checks.length}`} />
          <Stat label="Known issues on them" value={run.summary.known_violations.length} />
          <Stat label="Unexpected score changes" value={run.summary.sites_with_regressions} />
        </dl>
        <p className="mt-3 font-mono text-2xs text-muted-foreground">
          Science v{report.build.science_version} · build {report.build.version}
          {report.build.revision ? ` (${report.build.revision.slice(0, 8)})` : ""} · checked{" "}
          {formatDateTime(run.checked_at)} in {Math.round(run.runtime_ms)} ms
        </p>
      </FadeIn>

      <section aria-labelledby="how-heading">
        <FadeIn>
          <h2 id="how-heading" className="text-2xl font-semibold tracking-tight">
            How the checks work
          </h2>
        </FadeIn>
        <Stagger className="mt-6 grid grid-cols-1 gap-4 md:grid-cols-3">
          {HOW.map((item) => (
            <StaggerItem key={item.title}>
              <div className="h-full rounded-xl border border-border bg-card p-5">
                <item.Art className="size-14" />
                <h3 className="mt-3 font-semibold">{item.title}</h3>
                <p className="mt-1 text-sm text-muted-foreground">{item.body}</p>
              </div>
            </StaggerItem>
          ))}
        </Stagger>
      </section>

      <section aria-labelledby="scenes-heading">
        <FadeIn>
          <h2 id="scenes-heading" className="text-2xl font-semibold tracking-tight">
            Reference scenes
          </h2>
          <p className="mt-2 max-w-2xl text-muted-foreground">
            Real Sentinel-2 scenes from four continents, frozen with checksums: lakes, a river, and
            land and city controls that must never look like water. The production code scores each
            one exactly as it would score yours.
          </p>
        </FadeIn>
        <Disclosure
          keepMounted
          className="mt-6"
          title={`All ${run.sites.length} scenes and their checks`}
          summary={`${passed} of ${checks.length} physics checks pass. Open a scene to see each check and its measured value.`}
        >
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
            {run.sites.map((site) => (
              <SiteCard key={site.id} site={site} />
            ))}
          </div>
        </Disclosure>
        {run.cross_baseline.length > 0 ? (
          <FadeIn>
            <div className="mt-4 rounded-md border border-border bg-card p-5">
              <p className="eyebrow">Continuity check</p>
              <ul className="space-y-2 mt-2">
                {run.cross_baseline.map((check) => (
                  <CheckRow key={check.name} check={check} />
                ))}
              </ul>
            </div>
          </FadeIn>
        ) : null}
      </section>

      {live}

      {report.lab_truth || report.lab_truth_out_of_sample ? (
        <section aria-labelledby="lab-heading" className="space-y-4">
          <FadeIn>
            <h2 id="lab-heading" className="text-2xl font-semibold tracking-tight">
              Checked against lab samples
            </h2>
            <p className="mt-2 max-w-2xl text-muted-foreground">
              Water sampled by boat and measured in a lab, compared with what AquaLens read from the
              satellite on the same days.
            </p>
          </FadeIn>
          {report.lab_truth ? (
            <Disclosure
              keepMounted
              icon={<GlyphLab className="size-11" />}
              title="NOAA, western Lake Erie"
              summary={labSummary(report.lab_truth)}
            >
              <LabTruthSection lab={report.lab_truth} embedded />
            </Disclosure>
          ) : null}
          {report.lab_truth_out_of_sample ? (
            <Disclosure
              keepMounted
              icon={<GlyphAgency className="size-11" />}
              title="GLORIA, 11 countries, out of sample"
              summary={labSummary(report.lab_truth_out_of_sample)}
            >
              <OutOfSampleSection lab={report.lab_truth_out_of_sample} embedded />
            </Disclosure>
          ) : null}
        </section>
      ) : null}

      <section aria-labelledby="restatements-heading">
        <FadeIn>
          <h2 id="restatements-heading" className="text-2xl font-semibold tracking-tight">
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

      {loops.length > 0 ? <LoopTimeline loop={loops[0]!} others={loops.slice(1)} /> : null}

      {report.approvals.length > 0 ? <ApprovalsSection ledgers={report.approvals} /> : null}

      {report.footprint ? (
        <Disclosure
          keepMounted
          title="The footprint of these assessments"
          summary="Carbon, energy and water per assessment, measured and published."
        >
          <FootprintDigestSection digest={report.footprint} embedded />
        </Disclosure>
      ) : null}

      <Disclosure
        keepMounted
        title="Data and licences"
        summary={`${report.sources.length} open data sources, each with its licence.`}
      >
        <section aria-label="Data and licences">
          <ul className="divide-y divide-border rounded-md border border-border bg-card">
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
        </section>
      </Disclosure>
    </div>
  );
}

/** One line with the numbers that matter: rank correlation and the sample-first check. */
function labSummary(lab: {
  overall: { n: number; spearman_rho: number | null };
  sample_first?: SampleFirst | null;
}): string {
  const parts = [`${lab.overall.n} lab samples`];
  if (lab.overall.spearman_rho !== null)
    parts.push(`rank correlation ${lab.overall.spearman_rho.toFixed(2)}`);
  const worst = lab.sample_first?.top_pick_is_worst;
  if (
    worst &&
    lab.sample_first?.random_pick_is_worst !== undefined &&
    lab.sample_first?.random_pick_is_worst !== null
  ) {
    parts.push(
      `top-scored station was the worst on ${Math.round(worst.rate * 100)} % of days (random ${Math.round(lab.sample_first.random_pick_is_worst * 100)} %)`,
    );
  }
  return parts.join(" · ");
}

const HOW = [
  {
    Art: GlyphSatelliteImage,
    title: "Real scenes, frozen",
    body: "Each reference scene is a small cut of a real Sentinel-2 image, stored with its catalogue record and a SHA-256 checksum, so every build is tested on exactly the same pixels.",
  },
  {
    Art: GlyphSpectralBands,
    title: "Physics, not opinions",
    body: "Clear water must be dark in the infrared, land must not read as water, reflectance must stay physical. A reviewer cannot argue with these, and neither can a model.",
  },
  {
    Art: GlyphApproval,
    title: "Governed changes",
    body: "Any change that moves a public score needs a human science sign-off, a new science version and a restatement of every affected past assessment.",
  },
];

const STATUS: Record<
  EarthTruthStatus,
  { title: string; tone: string; icon: typeof ShieldCheck; lead: string }
> = {
  pass: {
    title: "Every reference scene passes",
    tone: "border-risk-low/40 bg-risk-low/10",
    icon: ShieldCheck,
    lead: "The frozen reference scenes behave as physics says they must, and no published score moved unexpectedly. The lakes watched every day are checked separately, further down.",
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
          <h2 className="text-2xl font-semibold tracking-tight">{s.title}</h2>
          <p className="mt-1 max-w-2xl text-foreground/85">{s.lead}</p>
          {status !== "pass" && reasons.length > 0 ? (
            <div className="mt-4">
              <p className="eyebrow">What we found</p>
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
      <dd className="mt-1 text-3xl font-semibold tracking-tight tabular-nums">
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
            {formatLatLng(site.lon, site.lat, 3)} · ESA baseline {site.processing_baseline ?? "n/a"}
          </p>
        </div>
        <Badge variant={tone}>
          {tone === "success" ? "passes" : tone === "warning" ? "known issue" : "new failure"}
        </Badge>
      </div>
      <div className="mt-3 flex flex-wrap gap-2 text-xs">
        <Badge variant="outline">{KIND_LABELS[site.kind] ?? site.kind}</Badge>
        {CONTROL_KINDS.has(site.kind) ? (
          // A control must never look like water. The app gives land no verdict, so the page
          // shows none either; the score Earth Truth still tracks for regressions stays in the API.
          <Badge variant="muted">not water · no score</Badge>
        ) : site.score !== null ? (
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
          <li key={r} className="flex gap-2 text-sm text-risk-high-fg dark:text-risk-high">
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
              : "text-risk-high-fg dark:text-risk-high",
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

function RestatementLog({ total, rows: latest }: { total: number; rows: Restatement[] }) {
  // The report carries the newest few; the whole public log loads on request.
  const [all, setAll] = useState<{ rows?: Restatement[]; loading?: boolean; failed?: boolean }>({});
  const loadAll = async () => {
    setAll({ loading: true });
    try {
      setAll({ rows: await api.listRestatements() });
    } catch {
      setAll({ failed: true });
    }
  };
  const rows = all.rows ?? latest;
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
  // One release usually restates many assessments for the same reason: say it once.
  const reasons = [...new Set(rows.map((r) => r.reason))];
  const shared = reasons.length === 1 ? reasons[0] : null;
  return (
    <>
      {shared ? (
        <p className="mt-6 max-w-3xl rounded-md border border-border bg-card p-4 text-sm">
          <span className="font-medium">Why: </span>
          <span className="text-muted-foreground">{shared}</span>
        </p>
      ) : null}
      <div
        className="mt-4 overflow-x-auto rounded-md border border-border"
        tabIndex={0}
        role="region"
        aria-label="Restated assessments"
      >
        <table className="w-full min-w-[480px] text-sm">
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
              {shared ? null : (
                <th scope="col" className="px-4 py-2 font-medium">
                  Why
                </th>
              )}
            </tr>
          </thead>
          <tbody className="divide-y divide-border">
            {rows.map((r) => (
              <tr key={r.id}>
                <td className="px-4 py-2 font-mono text-xs">{formatDate(r.created_at)}</td>
                <td className="px-4 py-2 font-mono text-xs">
                  v{r.from_version} → v{r.to_version}
                </td>
                <td className="px-4 py-2 tabular-nums">
                  {(r.old_score * 100).toFixed(1)} → {(r.new_score * 100).toFixed(1)}
                </td>
                <td className="px-4 py-2">
                  {r.old_level} → {r.new_level}
                </td>
                {shared ? null : <td className="px-4 py-2 text-muted-foreground">{r.reason}</td>}
              </tr>
            ))}
          </tbody>
        </table>
        {total > rows.length ? (
          <div className="flex flex-wrap items-center justify-between gap-2 border-t border-border px-4 py-2 text-xs text-muted-foreground">
            <span>
              Showing the latest {rows.length} of {total}.
            </span>
            {all.failed ? (
              <span>The full log could not be loaded.</span>
            ) : (
              <Button variant="outline" size="sm" onClick={loadAll} disabled={all.loading}>
                {all.loading ? "Loading…" : `Show all ${total}`}
              </Button>
            )}
          </div>
        ) : null}
      </div>
    </>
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
