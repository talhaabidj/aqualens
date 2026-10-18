"use client";

import { motion, useReducedMotion } from "framer-motion";
import { Cpu, Droplets, Leaf, Zap } from "lucide-react";
import type { ReactNode } from "react";

import { AnimatedNumber } from "@/components/motion/animated-number";
import { FadeIn } from "@/components/motion/fade-in";
import { fmt, LED_W, ledDuration } from "@/components/session/footprint-card";
import type { FootprintDigest } from "@/lib/api-types";

/** Grams up to a kilogram, then kilograms; millilitres up to a litre, then litres. */
function total(value: number, small: string, big: string): string {
  return value >= 1000 ? fmt(value / 1000, big) : fmt(value, small);
}

function day(at: string): string {
  return new Date(at).toLocaleDateString(undefined, { month: "short", day: "numeric" });
}

/**
 * What running AquaLens costs: every assessment stores an SCI receipt (ISO/IEC 21031), and this
 * section aggregates them. The bar series shows each recent assessment's carbon, oldest first,
 * so a change in cost (a leaner agent, a cleaner grid) is visible as a step.
 */
export function FootprintDigestSection({
  digest,
  embedded,
}: {
  digest: FootprintDigest;
  embedded?: boolean;
}) {
  const reduce = useReducedMotion();
  const peak = Math.max(...digest.recent.map((p) => p.co2e_g), Number.EPSILON);
  const first = digest.recent[0];
  const last = digest.recent[digest.recent.length - 1];
  const span =
    first && last && day(first.at) !== day(last.at)
      ? `${day(first.at)}–${day(last.at)}`
      : first
        ? day(first.at)
        : "";

  return (
    <section
      {...(embedded
        ? { "aria-label": "What an assessment costs the planet" }
        : { "aria-labelledby": "footprint-heading" })}
    >
      <FadeIn>
        {/* Inside a Disclosure the disclosure's title is the heading; a second one would repeat it. */}
        {embedded ? null : (
          <h2 id="footprint-heading" className="text-2xl font-semibold tracking-tight">
            What an assessment costs the planet
          </h2>
        )}
        <p className="mt-2 max-w-2xl text-muted-foreground">
          Every assessment stores a receipt of its own energy, carbon and water, computed with the
          Software Carbon Intensity standard from its measured compute and Gemini calls, with a 90 %
          uncertainty range. These figures come from the assessments this service actually ran.
        </p>
      </FadeIn>

      <FadeIn>
        <dl className="mt-6 grid grid-cols-2 gap-px overflow-hidden rounded-md border border-border bg-border sm:grid-cols-4">
          <DigestStat
            icon={<Leaf className="h-4 w-4 text-emerald-500" aria-hidden />}
            label="Carbon, typical assessment"
            value={digest.median_co2e_g}
            unit="g CO₂e"
            note={`${fmt(digest.p10_co2e_g, "g")}–${fmt(digest.p90_co2e_g, "g")} across assessments`}
          />
          <DigestStat
            icon={<Droplets className="h-4 w-4 text-sky-500" aria-hidden />}
            label="Water"
            value={digest.median_water_ml}
            unit="mL"
            note="On-site data-centre water, mostly cooling"
          />
          <DigestStat
            icon={<Zap className="h-4 w-4 text-amber-500" aria-hidden />}
            label="Energy"
            value={digest.median_energy_wh}
            unit="Wh"
            note={`A ${LED_W} W LED for about ${ledDuration(digest.median_energy_wh)}`}
          />
          <DigestStat
            icon={<Cpu className="h-4 w-4 text-violet-500" aria-hidden />}
            label="From Gemini"
            value={digest.llm_share * 100}
            unit="%"
            digits={0}
            note={
              digest.median_llm_tokens !== null
                ? `${digest.median_llm_tokens.toLocaleString()} tokens per assessment`
                : "Token counts not reported"
            }
          />
        </dl>
      </FadeIn>

      {digest.recent.length > 1 && first && last ? (
        <FadeIn>
          <figure className="mt-4 rounded-md border border-border bg-card p-5">
            <div
              className="flex h-28 items-end gap-[2px]"
              role="img"
              aria-label={`Carbon per assessment for the last ${digest.recent.length} assessments, oldest first: from ${fmt(first.co2e_g, "g")} on ${day(first.at)} to ${fmt(last.co2e_g, "g")} on ${day(last.at)}, peak ${fmt(peak, "g")}.`}
            >
              {digest.recent.map((p, i) => (
                <motion.div
                  key={`${p.at}-${i}`}
                  title={`${day(p.at)}: ${fmt(p.co2e_g, "g")} CO₂e, ${p.llm_calls} Gemini call${p.llm_calls === 1 ? "" : "s"}${p.llm_tokens !== null ? `, ${p.llm_tokens.toLocaleString()} tokens` : ""}`}
                  className="max-w-6 min-w-[3px] flex-1 origin-bottom rounded-t-sm bg-emerald-500/70 hover:bg-emerald-500"
                  style={{ height: `${Math.max(4, (p.co2e_g / peak) * 100)}%` }}
                  initial={reduce ? false : { scaleY: 0 }}
                  whileInView={{ scaleY: 1 }}
                  viewport={{ once: true }}
                  transition={{
                    duration: 0.4,
                    delay: reduce ? 0 : i * 0.012,
                    ease: [0.22, 1, 0.36, 1],
                  }}
                />
              ))}
            </div>
            <figcaption className="mt-3 flex flex-wrap justify-between gap-2 text-xs text-muted-foreground">
              <span>
                Carbon per assessment, last {digest.recent.length}, oldest first ({span})
              </span>
              <span className="tabular-nums">peak {fmt(peak, "g")}</span>
            </figcaption>
          </figure>
        </FadeIn>
      ) : null}

      <FadeIn>
        <p className="mt-3 font-mono text-2xs text-muted-foreground">
          All {digest.assessments.toLocaleString()} assessment
          {digest.assessments === 1 ? "" : "s"} so far: {total(digest.total_co2e_g, "g", "kg")}{" "}
          CO₂e, {total(digest.total_water_ml, "mL", "L")} water,{" "}
          {total(digest.total_energy_wh, "Wh", "kWh")} · typical values over the last{" "}
          {digest.window} · grid {digest.grid_g_per_kwh} g/kWh ({digest.region}) · method v
          {digest.method_version}
        </p>
      </FadeIn>
    </section>
  );
}

function DigestStat({
  icon,
  label,
  value,
  unit,
  note,
  digits,
}: {
  icon: ReactNode;
  label: string;
  value: number;
  unit: string;
  note: string;
  digits?: number;
}) {
  const format = (n: number) => (digits !== undefined ? n.toFixed(digits) : fmt(n, "").trimEnd());
  return (
    <div className="bg-card p-4">
      <dt className="flex items-center gap-1.5 text-xs text-muted-foreground">
        {icon}
        {label}
      </dt>
      <dd className="mt-1 text-3xl font-semibold tracking-tight tabular-nums">
        <AnimatedNumber value={value} format={format} />
        <span className="ms-1 text-base text-muted-foreground">{unit}</span>
      </dd>
      <dd className="mt-1 text-2xs text-muted-foreground">{note}</dd>
    </div>
  );
}
