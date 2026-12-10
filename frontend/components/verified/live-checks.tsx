"use client";

import { useQuery } from "@tanstack/react-query";
import { ArrowUpRight } from "lucide-react";
import type { ComponentType, ReactNode } from "react";

import { GlyphAgents, GlyphGauge, GlyphSatelliteImage } from "@/components/art/glyphs";
import { FadeIn } from "@/components/motion/fade-in";
import { api } from "@/lib/api-client";
import type { LiveLake, LiveReport, ProviderClause, ProviderToday } from "@/lib/api-types";
import { queryKeys } from "@/lib/query-keys";
import { cn } from "@/lib/utils";

/** The week's assessments by confidence (how well the water was seen), best first. */
const CONFIDENCE_COUNTS = [
  ["high", "high"],
  ["medium", "medium"],
  ["low", "low"],
  ["insufficient", "not enough water"],
] as const;

/** "Confidence: 21 high · 7 medium · 1 low · 0 not enough water", every look counted once. */
export function confidenceLine(byLevel: Record<string, number>): string {
  const parts = CONFIDENCE_COUNTS.map(([key, label]) => `${byLevel[key] ?? 0} ${label}`);
  // Looks scored before confidence was recorded.
  if (byLevel.unknown) parts.push(`${byLevel.unknown} not rated`);
  return `Confidence: ${parts.join(" · ")}`;
}

/** A lake fails when a check fails that no person has recorded as a known condition of it. */
const fails = (lake: LiveLake) => lake.failing.some((f) => !f.known);
const onlyKnown = (lake: LiveLake) => lake.failing.length > 0 && !fails(lake);

function failingCount(lakes: LiveLake[]): string {
  const n = lakes.filter(fails).length;
  return n === 1 ? "1 lake fails" : `${n} lakes fail`;
}

/** ", apart from 1 known lake condition" when a person recorded one; "" otherwise. */
export function knownNote(lakes: LiveLake[]): string {
  const n = lakes.filter(onlyKnown).length;
  if (!n) return "";
  return `, apart from ${n === 1 ? "1 known lake condition" : `${n} known lake conditions`}`;
}

/** "winam_gulf" → "Winam Gulf". */
export function placeName(site: string): string {
  return site
    .split("_")
    .map((w) => w.charAt(0).toUpperCase() + w.slice(1))
    .join(" ");
}

function utcTime(at?: string | null): string {
  return at ? `${new Date(at).toISOString().slice(0, 16).replace("T", " ")} UTC` : "–";
}

/**
 * The service checking itself, as the daily production check sees it: today's Upstream Watch on
 * the newest live Sentinel-2 scene of each watched lake, this week's assessments against the week
 * before, and whether the AI models are still served.
 */
export function LiveChecks() {
  const query = useQuery({
    queryKey: queryKeys.live,
    queryFn: api.getLive,
    staleTime: 5 * 60 * 1000,
    retry: 1,
  });
  return (
    <section aria-labelledby="live-heading">
      <FadeIn>
        <p className="eyebrow">Monitor, every day</p>
        <h2 id="live-heading" className="mt-1 text-2xl font-semibold tracking-tight">
          It checks itself on live imagery
        </h2>
        <p className="mt-2 max-w-2xl text-muted-foreground">
          Every morning the production science runs on the newest clear Sentinel-2 scene of each
          watched lake. A failed check opens an evidence issue on GitLab; a person decides what
          happens next.
        </p>
      </FadeIn>
      {query.isPending ? (
        <div
          className="mt-6 h-48 animate-pulse rounded-2xl bg-surface-2"
          role="status"
          aria-label="Loading"
        />
      ) : query.isError || !query.data ? (
        <p className="mt-6 text-sm text-muted-foreground">The live checks could not be read now.</p>
      ) : (
        <LiveChecksView live={query.data} />
      )}
    </section>
  );
}

export function LiveChecksView({ live }: { live: LiveReport }) {
  const up = live.upstream;
  const s = live.science;
  const available = live.models.models.filter((m) => m.available).length;
  const modelsChecked = live.models.status === "ok" || live.models.status === "retired";
  return (
    <div className="mt-6 grid grid-cols-1 gap-4 lg:grid-cols-3">
      <Card
        glyph={GlyphSatelliteImage}
        title="Newest satellite scenes"
        className="lg:col-span-2"
        note={
          up ? (
            <>
              Upstream Watch, {utcTime(up.checked_at)} ·{" "}
              <a href={up.job_url} className="underline underline-offset-4">
                the job
              </a>
              {up.inbox_url ? (
                <>
                  {" "}
                  ·{" "}
                  <a href={up.inbox_url} className="underline underline-offset-4">
                    what waits for a person
                  </a>
                </>
              ) : null}
            </>
          ) : null
        }
      >
        {up ? (
          <>
            <p className={cn("font-medium", up.healthy ? "text-foreground" : "text-risk-high-fg")}>
              {up.healthy
                ? `Today every watched lake passes the physics checks${knownNote(up.lakes)}.`
                : `Today ${failingCount(up.lakes)} a physics check on the newest image${
                    up.new_baselines.length
                      ? `; new processing baseline ${up.new_baselines.join(", ")}`
                      : ""
                  }.`}
              {up.issue ? (
                <>
                  {" "}
                  <a
                    href={up.issue.url}
                    className="inline-flex items-center gap-0.5 underline underline-offset-4"
                  >
                    Evidence: #{up.issue.iid}
                    <ArrowUpRight className="size-3.5" aria-hidden />
                  </a>
                </>
              ) : null}
            </p>
            <ul
              className="mt-3 grid grid-cols-1 gap-x-6 gap-y-1.5 sm:grid-cols-2"
              aria-label="Watched lakes"
            >
              {up.lakes.map((lake) => (
                <LakeRow key={lake.site} lake={lake} />
              ))}
            </ul>
          </>
        ) : (
          <p className="text-sm text-muted-foreground">
            Today&rsquo;s run could not be read from GitLab.
          </p>
        )}
      </Card>
      <div className="grid grid-cols-1 gap-4">
        <Card
          glyph={GlyphGauge}
          title={`Assessments, last ${s.window_days} days`}
          note={
            s.status === "too_few"
              ? "Too few to compare with the week before."
              : s.status === "degraded"
                ? "More looks without enough clear water than the week before."
                : "Steady against the week before."
          }
        >
          <p className="text-3xl font-semibold tracking-tight tabular-nums">{s.recent.n}</p>
          <p className="text-xs text-muted-foreground">{confidenceLine(s.recent.by_level)}</p>
        </Card>
        <Card
          glyph={GlyphAgents}
          title="AI models"
          note={live.models.status === "retired" ? "A configured model is no longer served." : null}
        >
          {modelsChecked ? (
            <p className="text-3xl font-semibold tracking-tight tabular-nums">
              {available}
              <span className="text-base font-normal text-muted-foreground">
                {" "}
                of {live.models.models.length} served
              </span>
            </p>
          ) : (
            <p className="text-sm text-muted-foreground">
              {live.models.status === "not_checked"
                ? "Not checked on this deployment."
                : "Could not be checked just now."}
            </p>
          )}
        </Card>
      </div>
      {up?.provider?.checked ? (
        <ProviderCard provider={up.provider} className="lg:col-span-3" />
      ) : null}
    </div>
  );
}

/** The data provider clauses in words; the code name stays in the tooltip. */
const CLAUSE_WORDS: Record<string, string> = {
  baseline_matches_metadata: "Processing version matches ESA's own metadata",
  offset_matches_baseline: "Brightness offset is the one AquaLens applies",
  nodata_declared: "Image files mark their empty pixels",
  nodata_pixels_unscored: "No empty pixel reached AquaLens's scores",
  one_copy_per_acquisition: "One copy of each satellite pass",
  scale_offset_published: "Catalogue publishes scale and offset",
};

const clauseFails = (c: ProviderClause) => c.failing.length > 0;

/** "The data provider changed: 1 clause no longer holds." or the healthy sentence. */
export function providerHeadline(p: ProviderToday): string {
  const broken = p.clauses.filter((c) => c.severity === "break" && clauseFails(c) && !c.known);
  if (!broken.length) {
    return "Planetary Computer still delivers what AquaLens's science assumes.";
  }
  const n =
    broken.length === 1 ? "1 clause no longer holds" : `${broken.length} clauses no longer hold`;
  return `The data provider changed: ${n}. AquaLens's results are ${
    p.affects_aqualens ? "affected" : "not affected"
  }.`;
}

function ProviderCard({ provider, className }: { provider: ProviderToday; className?: string }) {
  return (
    <Card
      glyph={GlyphSatelliteImage}
      title="Data provider: Planetary Computer"
      className={className}
      note="Checked on the same scenes: what the files and the catalogue say against what AquaLens's science assumes."
    >
      <p className={cn("font-medium", provider.healthy ? "text-foreground" : "text-risk-high-fg")}>
        {providerHeadline(provider)}
        {provider.issue ? (
          <>
            {" "}
            <a
              href={provider.issue.url}
              className="inline-flex items-center gap-0.5 underline underline-offset-4"
            >
              Evidence: #{provider.issue.iid}
              <ArrowUpRight className="size-3.5" aria-hidden />
            </a>
          </>
        ) : null}
      </p>
      <ul
        className="mt-3 grid grid-cols-1 gap-x-6 gap-y-1.5 sm:grid-cols-2"
        aria-label="Data provider checks"
      >
        {provider.clauses.map((c) => (
          <ClauseRow key={c.name} clause={c} />
        ))}
      </ul>
    </Card>
  );
}

function ClauseRow({ clause }: { clause: ProviderClause }) {
  const failing = clauseFails(clause);
  const info = clause.severity !== "break";
  const unread = clause.unread ?? 0;
  const total = clause.passing + clause.failing.length + unread;
  const notRead = unread ? ` · ${unread} not read` : "";
  const status = failing
    ? `${info ? "note" : clause.known ? "known" : "fails"} · ${clause.failing.length} of ${total} lakes${notRead}`
    : clause.passing
      ? `holds · ${clause.passing} of ${total} lakes${notRead}`
      : `not read · ${total} lakes`;
  return (
    <li className="border-b border-border/60 py-1 text-sm" title={clause.name}>
      <div className="flex items-baseline justify-between gap-3">
        <span className="min-w-0">
          <span
            aria-hidden
            className={cn(
              "me-2 inline-block size-2 rounded-full",
              failing
                ? info || clause.known
                  ? "bg-risk-medium"
                  : "bg-risk-high"
                : clause.passing
                  ? "bg-risk-low"
                  : "bg-muted-foreground/50",
            )}
          />
          {CLAUSE_WORDS[clause.name] ?? clause.name}
        </span>
        <span className="shrink-0 text-xs text-muted-foreground tabular-nums">{status}</span>
      </div>
      {failing ? (
        <p
          className={cn(
            "ms-4 text-xs",
            info || clause.known ? "text-muted-foreground" : "text-risk-high-fg",
          )}
        >
          {clause.failing[0]!.observed}; expected {clause.expected}
          {clause.known ? ` · known: ${clause.known}` : null}
        </p>
      ) : null}
    </li>
  );
}

/** The physics checks in words; the code name stays in the tooltip. */
const CHECK_WORDS: Record<string, string> = {
  dark_water_nir_p10: "water too bright in near-infrared",
  dark_water_swir: "water too bright in short-wave infrared",
  water_swir_p50: "water too bright in short-wave infrared",
  reflectance_in_range: "reflectance out of range",
  reflectance_bounds: "reflectance out of range",
};

function LakeRow({ lake }: { lake: LiveLake }) {
  const failing = fails(lake);
  const known = onlyKnown(lake);
  return (
    <li className="border-b border-border/60 py-1 text-sm">
      <div className="flex items-baseline justify-between gap-3">
        <span className="min-w-0">
          <span
            aria-hidden
            className={cn(
              "me-2 inline-block size-2 rounded-full",
              failing
                ? "bg-risk-high"
                : known
                  ? "bg-risk-medium"
                  : lake.skipped || lake.error
                    ? "bg-muted-foreground/50"
                    : "bg-risk-low",
            )}
          />
          {placeName(lake.site)}
        </span>
        <span className="shrink-0 text-xs text-muted-foreground tabular-nums">
          {failing
            ? `fails · ${lake.acquired ?? ""}`
            : known
              ? `known condition · ${lake.acquired ?? ""}`
              : lake.skipped
                ? "cloud: no clear scene"
                : lake.error
                  ? "not read"
                  : `passes · ${lake.acquired ?? ""}`}
        </span>
      </div>
      {lake.failing.map((f) => (
        <p
          key={f.check}
          className={cn("ms-4 text-xs", f.known ? "text-muted-foreground" : "text-risk-high-fg")}
          title={f.check}
        >
          {CHECK_WORDS[f.check] ?? f.check}: {f.value.toFixed(3)}, limit {f.limit.toFixed(3)}
          {f.known ? ` · known lake condition: ${f.known}` : null}
        </p>
      ))}
    </li>
  );
}

function Card({
  glyph: Glyph,
  title,
  note,
  className,
  children,
}: {
  glyph: ComponentType<{ className?: string }>;
  title: string;
  note?: ReactNode;
  className?: string;
  children: ReactNode;
}) {
  return (
    <FadeIn className={className}>
      <div className="group h-full rounded-2xl border border-border bg-card p-5 shadow-elev-1">
        <div className="flex items-center gap-3">
          <Glyph className="size-10" />
          <h3 className="font-semibold tracking-tight">{title}</h3>
        </div>
        <div className="mt-4">{children}</div>
        {note ? <p className="mt-3 text-xs text-muted-foreground">{note}</p> : null}
      </div>
    </FadeIn>
  );
}
