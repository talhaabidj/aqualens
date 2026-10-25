import { FlaskConical } from "lucide-react";

import { FadeIn } from "@/components/motion/fade-in";
import type {
  ForecastCheck,
  LabTruth,
  LabTruthBlock,
  OutOfSampleLabTruth,
  SampleFirst,
} from "@/lib/api-types";

const NCEI = "https://doi.org/10.25921/11da-3x54";

function rho(b: LabTruthBlock): string {
  return b.spearman_rho === null || !b.ci95
    ? "too few"
    : `${b.spearman_rho.toFixed(2)} (${b.ci95[0].toFixed(2)}–${b.ci95[1].toFixed(2)})`;
}

function signed(value: number): string {
  return `${value > 0 ? "+" : value < 0 ? "−" : ""}${Math.abs(value).toFixed(1)}`;
}

/**
 * Lab truth: AquaLens's chlorophyll signal against NOAA water samples from western Lake Erie,
 * matched to a clear Sentinel-2 overpass on the sample day or the day before or after. A report,
 * not a pass/fail check.
 */
/** What the public risk level flags against the lab: alerts caught, false alarms, band agreement. */
function RiskLevelTruth({ block }: { block: LabTruthBlock }) {
  const r = block.risk_level;
  if (!r) return null;
  const stats = [
    {
      value: `${r.of_those_flagged_medium_or_high} of ${r.alert_level_1_or_above}`,
      label: "samples at or above the WHO alert level (12 µg/L) flagged medium or high",
    },
    {
      value: `${r.of_those_flagged_medium_or_high_anyway} of ${r.below_alert_level_1}`,
      label: "samples below it flagged anyway: the false alarms",
    },
    {
      value: `${Math.round(r.who_band_agreement * 100)} %`,
      label: "of risk levels in the lab's own WHO band",
    },
    ...(r.alert_precision != null
      ? [
          {
            value: `${Math.round(r.alert_precision * 100)} %`,
            label: "of flags were at the alert level (precision)",
          },
        ]
      : []),
    ...(r.alert_recall != null
      ? [
          {
            value: `${Math.round(r.alert_recall * 100)} %`,
            label: "of alert-level samples flagged (recall)",
          },
        ]
      : []),
  ];
  return (
    <div className="mt-4">
      <h3 className="text-sm font-medium">What the risk level flags</h3>
      <dl className="mt-2 grid grid-cols-1 gap-px overflow-hidden rounded-md border border-border bg-border sm:grid-cols-3 lg:grid-cols-5">
        {stats.map((s) => (
          <div key={s.label} className="flex flex-col bg-card p-4">
            <dt className="text-xs text-muted-foreground">{s.label}</dt>
            <dd className="order-first text-2xl font-semibold tracking-tight tabular-nums">
              {s.value}
            </dd>
          </div>
        ))}
      </dl>
    </div>
  );
}

const pct = (x: number) => `${Math.round(x * 100)} %`;

/**
 * What the rates show, said only as far as the paired comparison allows: persistence "worse
 * than", "better than" or "not clearly different from" a lab's own last result, from the
 * bootstrap of the per-pair difference (the two guesses are scored on the same pairs).
 */
export function forecastConclusion(check: ForecastCheck): string {
  const d = check.persistence_minus_lab;
  const points = (x: number) => `${x > 0 ? "+" : ""}${Math.round(x * 100)}`;
  const paired = d
    ? ` (${points(d.difference)} points against the lab's own last result, 95 % CI ${points(d.ci95[0])} to ${points(d.ci95[1])})`
    : "";
  if (d && d.ci95[1] < 0) {
    return `So AquaLens does not forecast: carrying the last look forward is worse than carrying the last lab result${paired}, and the page says so where a reader might expect one.`;
  }
  if (d && d.ci95[0] > 0) {
    return `Carrying the last look forward beats carrying the last lab result here${paired}. AquaLens still fits no forecast model; it shows this persistence rate beside each latest look.`;
  }
  return `So AquaLens does not forecast: carrying the last look forward is not clearly better than carrying the last lab result${paired}, and the page says so where a reader might expect one.`;
}

/** The honest answer to "can it forecast?": persistence against the lab, beside what a lab's own
 *  last result and the satellite's own nowcast manage. */
export function ForecastCheckView({
  result,
  label,
}: {
  result?: ForecastCheck | null;
  label: string;
}) {
  const p = result?.persistence;
  const lp = result?.lab_persistence;
  const nc = result?.nowcast;
  if (!result || !result.pairs || !p || !lp || !nc || p.rate === null || !p.ci95) return null;
  const rows = [
    { text: "the last satellite look, carried forward (persistence)", block: p },
    { text: "the last lab result, carried forward", block: lp },
    { text: "the satellite on the day itself (the ceiling)", block: nc },
  ];
  return (
    <div className="mt-4">
      <h3 className="text-sm font-medium">
        Can the last look say what the next sample will be? ({label})
      </h3>
      <p className="mt-1 text-xs text-muted-foreground">
        {result.pairs} pairs of consecutive samples at {result.stations} stations,{" "}
        {result.window_days ? `${result.window_days[0]} to ${result.window_days[1]}` : "a few"} days
        apart. How often each guess was in the later sample&apos;s WHO band:
      </p>
      <dl className="mt-2 grid grid-cols-1 gap-px overflow-hidden rounded-md border border-border bg-border sm:grid-cols-3">
        {rows.map((r) => (
          <div key={r.text} className="flex flex-col bg-card p-4">
            <dt className="text-xs text-muted-foreground">{r.text}</dt>
            <dd className="order-first text-2xl font-semibold tracking-tight tabular-nums">
              {pct(r.block.rate ?? 0)}
              {r.block.ci95 ? (
                <span className="ms-2 text-xs text-muted-foreground">
                  95 % CI {pct(r.block.ci95[0])}–{pct(r.block.ci95[1])}
                </span>
              ) : null}
            </dd>
          </div>
        ))}
      </dl>
      <p className="mt-2 text-xs text-muted-foreground">{forecastConclusion(result)}</p>
    </div>
  );
}

/**
 * The product's promise checked against the lab: on survey days with several stations, was the
 * station AquaLens scores highest where the lab found alert-level, or the worst, water? A random
 * pick is the baseline.
 */
export function SampleFirstCheck({
  result,
  label,
}: {
  result?: SampleFirst | null;
  label: string;
}) {
  const alert = result?.top_pick_at_alert_level;
  const worst = result?.top_pick_is_worst;
  if (!result || !result.days || !alert || !worst) return null;
  const rows = [
    {
      value: pct(worst.rate),
      random: pct(result.random_pick_is_worst ?? 0),
      text: "of days the station scored highest was the worst one the lab found",
      ci: worst.ci95,
    },
    {
      value: pct(alert.rate),
      random: pct(result.random_pick_at_alert_level ?? 0),
      text: "of days it was at the WHO alert level (12 µg/L)",
      ci: alert.ci95,
    },
  ];
  return (
    <div className="mt-4">
      <h3 className="text-sm font-medium">Where to sample first, checked ({label})</h3>
      <dl className="mt-2 grid grid-cols-1 gap-px overflow-hidden rounded-md border border-border bg-border sm:grid-cols-2">
        {rows.map((r) => (
          <div key={r.text} className="flex flex-col bg-card p-4">
            <dt className="text-xs text-muted-foreground">
              {r.text}; a random station: {r.random}
            </dt>
            <dd className="order-first text-2xl font-semibold tracking-tight tabular-nums">
              {r.value}
              <span className="ms-2 text-xs text-muted-foreground">
                95 % CI {pct(r.ci[0])}–{pct(r.ci[1])}
              </span>
            </dd>
          </div>
        ))}
      </dl>
      {result.budget ? (
        <SamplesSaved budget={result.budget} usd={result.usd_per_sample ?? null} />
      ) : null}
      <p className="mt-1 text-2xs text-muted-foreground">
        {result.days} survey days with at least three stations sampled ({result.stations_per_day} a
        day on average) and one at the alert level.
      </p>
    </div>
  );
}

/** The sampling budget: samples a day to catch the worst station on most days, each order. */
function SamplesSaved({
  budget,
  usd,
}: {
  budget: NonNullable<SampleFirst["budget"]>;
  usd: number | null;
}) {
  if (!budget.aqualens || !budget.random) return null;
  const saved = budget.random - budget.aqualens;
  const ci = budget.saved_ci95;
  return (
    <div className="mt-px rounded-md border border-border bg-card p-4">
      <p className="text-2xl font-semibold tracking-tight tabular-nums">
        {budget.aqualens}
        <span className="text-base font-normal text-muted-foreground">
          {" "}
          samples a day, against {budget.random} in a random order
        </span>
      </p>
      <p className="mt-1 text-xs text-muted-foreground">
        to catch the worst station on {Math.round(budget.coverage * 100)} % of survey days: {saved}{" "}
        fewer
        {ci ? ` (95 % CI ${ci[0]}–${ci[1]})` : ""}
        {usd ? `, about US$${saved * usd} a survey day at US$${usd} an ELISA test` : ""}
      </p>
    </div>
  );
}

/** Rank correlation year by year: whether the agreement holds over time, n beside each. */
export function YearByYear({
  years,
  note,
}: {
  years?: Record<string, LabTruthBlock>;
  note?: string;
}) {
  const rows = Object.entries(years ?? {}).sort(([a], [b]) => a.localeCompare(b));
  if (rows.length < 2) return null;
  return (
    <div className="mt-4">
      <h3 className="text-sm font-medium">Year by year</h3>
      <dl className="mt-2 flex flex-wrap gap-px overflow-hidden rounded-md border border-border bg-border">
        {rows.map(([year, b]) => (
          <div key={year} className="flex min-w-24 flex-1 flex-col bg-card p-3">
            <dt className="text-2xs text-muted-foreground">
              {year} · {b.n} samples
            </dt>
            <dd className="order-first text-xl font-semibold tracking-tight tabular-nums">
              {b.spearman_rho === null || b.spearman_rho === undefined
                ? "–"
                : b.spearman_rho.toFixed(2)}
            </dd>
          </div>
        ))}
      </dl>
      <p className="mt-1 text-2xs text-muted-foreground">
        Spearman rank correlation per year; a dash where a year has fewer than 5 samples.
        {note ? ` ${note}` : ""}
      </p>
    </div>
  );
}

export function LabTruthSection({ lab, embedded }: { lab: LabTruth; embedded?: boolean }) {
  // The offset era first: it is the one the science fix has to improve.
  const eras = Object.entries(lab.by_era).sort(
    ([a], [b]) => Number(!a.includes("offset")) - Number(!b.includes("offset")),
  );
  return (
    <section
      {...(embedded
        ? { "aria-label": "Checked against lab samples" }
        : { "aria-labelledby": "lab-truth-heading" })}
    >
      <FadeIn>
        {/* Inside a Disclosure the disclosure's title is the heading; a second one would repeat it. */}
        {embedded ? null : (
          <h2 id="lab-truth-heading" className="text-2xl font-semibold tracking-tight">
            Checked against lab samples
          </h2>
        )}
        <p className="mt-2 max-w-2xl text-muted-foreground">
          Physics checks catch impossible numbers; lab samples tell us whether the numbers mean
          anything. NOAA has sampled fixed stations in western Lake Erie every week since 2012. We
          matched {lab.overall.n} of their samples ({lab.first_sample.slice(0, 4)}–
          {lab.last_sample.slice(0, 4)}) to a clear Sentinel-2 overpass on the sample day or the day
          before or after, and compare them with what AquaLens computes from the same pixels.
        </p>
      </FadeIn>

      <FadeIn>
        <div className="mt-6 grid grid-cols-1 gap-px overflow-hidden rounded-md border border-border bg-border sm:grid-cols-[1fr_2fr]">
          <div className="bg-card p-5">
            <p className="flex items-center gap-1.5 text-xs text-muted-foreground">
              <FlaskConical className="size-4 text-emerald-500" aria-hidden />
              Chlorophyll signal vs lab chlorophyll-a
            </p>
            <p className="mt-1 text-4xl font-semibold tracking-tight tabular-nums">
              {lab.overall.spearman_rho?.toFixed(2) ?? "–"}
            </p>
            <p className="text-xs text-muted-foreground">
              Spearman rank correlation, 95 % interval{" "}
              {lab.overall.ci95
                ? `${lab.overall.ci95[0].toFixed(2)}–${lab.overall.ci95[1].toFixed(2)}`
                : "–"}
            </p>
          </div>
          <div
            className="overflow-x-auto bg-card p-5"
            tabIndex={0}
            role="region"
            aria-label="Lab truth by Sentinel-2 processing baseline"
          >
            <table className="w-full text-sm">
              <caption className="sr-only">Lab truth by Sentinel-2 processing baseline</caption>
              <thead className="text-left text-2xs tracking-wider text-muted-foreground uppercase">
                <tr>
                  <th className="pe-3 pb-2 font-medium">Sentinel-2 baseline</th>
                  <th className="pe-3 pb-2 font-medium">Samples</th>
                  <th className="pe-3 pb-2 font-medium">Rank correlation</th>
                  <th className="pe-3 pb-2 font-medium">Chlorophyll estimate bias</th>
                  <th className="pb-2 font-medium">Same WHO band as the lab</th>
                </tr>
              </thead>
              <tbody className="tabular-nums">
                {eras.map(([era, b]) => (
                  <tr key={era} className="border-t border-border">
                    <td className="py-2 pe-3">{era}</td>
                    <td className="py-2 pe-3">{b.n}</td>
                    <td className="py-2 pe-3">{rho(b)}</td>
                    <td className="py-2 pe-3">
                      {b.chla_estimate ? `${signed(b.chla_estimate.median_bias_ug_l)} µg/L` : "–"}
                    </td>
                    <td className="py-2">
                      {b.chla_estimate
                        ? `${Math.round(b.chla_estimate.who_band_agreement * 100)} %`
                        : "–"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </FadeIn>

      <FadeIn>
        <RiskLevelTruth block={lab.overall} />
        <SampleFirstCheck result={lab.sample_first} label="NOAA, western Lake Erie" />
        <ForecastCheckView result={lab.forecast} label="NOAA, western Lake Erie" />
        <YearByYear years={lab.by_year} />
      </FadeIn>

      <FadeIn>
        <p className="mt-3 max-w-3xl text-sm text-muted-foreground">
          The ranking holds on scenes with ESA&apos;s 2022 offset, but absolute values do not: the
          published chlorophyll estimate (Mishra &amp; Mishra 2012, not fitted to these samples)
          reads lower than the lab and lands in the lab&apos;s WHO alert band less often. The two
          groups differ in year and conditions, so the offset fix is judged on the same scenes. Only{" "}
          {lab.overall.microcystin_at_or_above_epa} matched samples reached the US EPA microcystin
          criterion ({lab.epa_microcystin_ug_l} µg/L), too few to claim anything about toxins.
        </p>
        {lab.planner_calibration ? (
          <div className="mt-4 max-w-3xl rounded-md border border-border bg-card p-4 text-sm">
            <p className="font-medium">
              The sampling planner&rsquo;s uncertainty comes from these samples
            </p>
            <p className="mt-1 text-muted-foreground">
              At the moment of a satellite look, the chlorophyll part of the score is within{" "}
              <span className="font-mono text-foreground">
                {lab.planner_calibration.sigma_at_look_points.toFixed(1)} points
              </span>{" "}
              of the lab (RMS, {lab.planner_calibration.look_n} match-ups before 2022), and it moves
              by{" "}
              <span className="font-mono text-foreground">
                {lab.planner_calibration.drift_points_per_day.toFixed(2)} points a day
              </span>{" "}
              after that ({lab.planner_calibration.lab_pairs.toLocaleString("en")} pairs of lab
              samples at the same station, 1 to 30 days apart). {lab.planner_calibration.limits}
            </p>
          </div>
        ) : null}
        <p className="mt-2 font-mono text-2xs text-muted-foreground">
          Source: NOAA GLERL / CIGLR western Lake Erie HABs monitoring,{" "}
          <a href={NCEI} target="_blank" rel="noreferrer" className="underline underline-offset-2">
            NCEI doi:10.25921/11da-3x54
          </a>
        </p>
      </FadeIn>
    </section>
  );
}

/**
 * The same check on lab samples no AquaLens choice was made on: GLORIA's lakes and rivers
 * worldwide, Lake Erie left out. Published as it comes out, including where it is weaker.
 */
export function OutOfSampleSection({
  lab,
  embedded,
}: {
  lab: OutOfSampleLabTruth;
  embedded?: boolean;
}) {
  const regions = Object.entries(lab.by_region).sort(([, a], [, b]) => b.n - a.n);
  return (
    <section
      {...(embedded
        ? { "aria-label": "Checked out of sample" }
        : { "aria-labelledby": "out-of-sample-heading" })}
    >
      <FadeIn>
        {/* Inside a Disclosure the disclosure's title is the heading; a second one would repeat it. */}
        {embedded ? null : (
          <h2 id="out-of-sample-heading" className="text-2xl font-semibold tracking-tight">
            Checked out of sample
          </h2>
        )}
        <p className="mt-2 max-w-2xl text-muted-foreground">
          Every threshold in AquaLens was set before these samples were looked at. GLORIA collects
          lab chlorophyll-a from lakes and rivers worldwide; we matched {lab.overall.n} of{" "}
          {lab.samples_considered.toLocaleString("en")} lake and river samples (
          {lab.first_sample.slice(0, 4)}–{lab.last_sample.slice(0, 4)}, {lab.places} places in{" "}
          {lab.countries.length} countries, Lake Erie left out) to a clear Sentinel-2 overpass on
          the sample day or the day before or after, with the same rule as above. Half of them are
          within 2.4 hours of the sample; keeping only those within 24 hours gives 0.70.
        </p>
      </FadeIn>

      <FadeIn>
        <div className="mt-6 grid grid-cols-1 gap-px overflow-hidden rounded-md border border-border bg-border sm:grid-cols-[1fr_2fr]">
          <div className="bg-card p-5">
            <p className="flex items-center gap-1.5 text-xs text-muted-foreground">
              <FlaskConical className="size-4 text-sky-500" aria-hidden />
              Chlorophyll signal vs lab chlorophyll-a
            </p>
            <p className="mt-1 text-4xl font-semibold tracking-tight tabular-nums">
              {lab.overall.spearman_rho?.toFixed(2) ?? "–"}
            </p>
            <p className="text-xs text-muted-foreground">
              Spearman rank correlation, 95 % interval{" "}
              {lab.overall.ci95
                ? `${lab.overall.ci95[0].toFixed(2)}–${lab.overall.ci95[1].toFixed(2)}`
                : "–"}
            </p>
          </div>
          <div
            className="overflow-x-auto bg-card p-5"
            tabIndex={0}
            role="region"
            aria-label="Out-of-sample lab truth by region"
          >
            <table className="w-full text-sm">
              <caption className="sr-only">Out-of-sample lab truth by region</caption>
              <thead className="text-left text-2xs tracking-wider text-muted-foreground uppercase">
                <tr>
                  <th className="pe-3 pb-2 font-medium">Region</th>
                  <th className="pe-3 pb-2 font-medium">Samples</th>
                  <th className="pe-3 pb-2 font-medium">Lab chlorophyll (median)</th>
                  <th className="pe-3 pb-2 font-medium">Rank correlation</th>
                  <th className="pe-3 pb-2 font-medium">Risk level in the lab&apos;s WHO band</th>
                  <th className="pb-2 font-medium">False alarms</th>
                </tr>
              </thead>
              <tbody className="tabular-nums">
                {regions.map(([name, b]) => (
                  <tr key={name} className="border-t border-border">
                    <td className="py-2 pe-3">{name}</td>
                    <td className="py-2 pe-3">{b.n}</td>
                    <td className="py-2 pe-3">
                      {b.median_lab_chla_ug_l == null ? "–" : `${b.median_lab_chla_ug_l} µg/L`}
                    </td>
                    <td className="py-2 pe-3">{rho(b)}</td>
                    <td className="py-2 pe-3">
                      {b.risk_level
                        ? `${Math.round(b.risk_level.who_band_agreement * 100)} %`
                        : "–"}
                    </td>
                    <td className="py-2">
                      {b.risk_level
                        ? `${b.risk_level.of_those_flagged_medium_or_high_anyway} of ${b.risk_level.below_alert_level_1}`
                        : "–"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </FadeIn>

      <FadeIn>
        <RiskLevelTruth block={lab.overall} />
        <SampleFirstCheck result={lab.sample_first} label="GLORIA, out of sample" />
        <YearByYear
          years={lab.by_year}
          note="The years differ in which lakes were sampled: a year made up mostly of clear lakes reads like the clear lakes in the table above."
        />
      </FadeIn>

      <FadeIn>
        <p className="mt-3 max-w-3xl text-sm text-muted-foreground">
          Clear lakes are the weak spot. Where the lab found little chlorophyll (a median of a few
          µg/L, as in the European and Oceanian lakes here) the satellite signal is small: the
          ranking is weaker, and about half of the samples below the alert level are still rated
          medium. AquaLens was not changed after seeing this, so the check stays out of sample.
          GLORIA has no toxin measurements, so it says nothing about microcystin. A region with few
          samples gives a wide interval.
        </p>
        <p className="mt-2 font-mono text-2xs text-muted-foreground">
          Source: {lab.source},{" "}
          <a
            href={lab.url}
            target="_blank"
            rel="noreferrer"
            className="underline underline-offset-2"
          >
            doi:10.1594/PANGAEA.948492
          </a>
          , {lab.licence}
        </p>
      </FadeIn>
    </section>
  );
}
