import { FlaskConical } from "lucide-react";

import { FadeIn } from "@/components/motion/fade-in";
import type { LabTruth, LabTruthBlock } from "@/lib/api-types";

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
 * matched to a clear Sentinel-2 overpass within a day. A report, not a pass/fail check.
 */
/** What the public risk level flags against the lab: alerts caught, false alarms, band agreement. */
function RiskLevelTruth({ lab }: { lab: LabTruth }) {
  const r = lab.overall.risk_level;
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
            <dd className="order-first font-display text-2xl tracking-tight tabular-nums">
              {s.value}
            </dd>
          </div>
        ))}
      </dl>
    </div>
  );
}

export function LabTruthSection({ lab }: { lab: LabTruth }) {
  // The offset era first: it is the one the science fix has to improve.
  const eras = Object.entries(lab.by_era).sort(
    ([a], [b]) => Number(!a.includes("offset")) - Number(!b.includes("offset")),
  );
  return (
    <section aria-labelledby="lab-truth-heading">
      <FadeIn>
        <h2 id="lab-truth-heading" className="font-display text-2xl tracking-tight">
          Checked against lab samples
        </h2>
        <p className="mt-2 max-w-2xl text-muted-foreground">
          Physics checks catch impossible numbers; lab samples tell us whether the numbers mean
          anything. NOAA has sampled fixed stations in western Lake Erie every week since 2012. We
          matched {lab.overall.n} of their samples ({lab.first_sample.slice(0, 4)}–
          {lab.last_sample.slice(0, 4)}) to a clear Sentinel-2 overpass within a day and compare
          them with what AquaLens computes from the same pixels.
        </p>
      </FadeIn>

      <FadeIn>
        <div className="mt-6 grid grid-cols-1 gap-px overflow-hidden rounded-md border border-border bg-border sm:grid-cols-[1fr_2fr]">
          <div className="bg-card p-5">
            <p className="flex items-center gap-1.5 text-xs text-muted-foreground">
              <FlaskConical className="size-4 text-emerald-500" aria-hidden />
              Chlorophyll signal vs lab chlorophyll-a
            </p>
            <p className="mt-1 font-display text-4xl tracking-tight tabular-nums">
              {lab.overall.spearman_rho?.toFixed(2) ?? "–"}
            </p>
            <p className="text-xs text-muted-foreground">
              Spearman rank correlation, 95 % interval{" "}
              {lab.overall.ci95
                ? `${lab.overall.ci95[0].toFixed(2)}–${lab.overall.ci95[1].toFixed(2)}`
                : "–"}
            </p>
          </div>
          <div className="overflow-x-auto bg-card p-5">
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
        <RiskLevelTruth lab={lab} />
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
