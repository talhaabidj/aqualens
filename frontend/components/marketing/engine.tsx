import Link from "next/link";
import type { ComponentType } from "react";

import {
  GlyphAnalyst,
  GlyphAnswer,
  GlyphCoordinator,
  GlyphGauge,
  GlyphHistorian,
  GlyphOpenData,
  GlyphPdf,
  GlyphReporter,
  GlyphSatelliteImage,
  GlyphScout,
  GlyphSpectralBands,
  GlyphTrace,
  GlyphWaterMap,
} from "@/components/art/glyphs";
import { FadeIn } from "@/components/motion/fade-in";

type Glyph = ComponentType<{ className?: string }>;
type Node = { Glyph: Glyph; title: string; note: string };

/** The deterministic core: the same image always gives the same score. */
const CORE: Node[] = [
  { Glyph: GlyphWaterMap, title: "The water", note: "outline traced from the map" },
  {
    Glyph: GlyphSatelliteImage,
    title: "Sentinel-2 image",
    note: "the newest scene that sees the water",
  },
  {
    Glyph: GlyphSpectralBands,
    title: "Six spectral indices",
    note: "NDWI · MNDWI · NDTI · NDCI · NDVI · WRI",
  },
  { Glyph: GlyphGauge, title: "Risk score", note: "0–100, level and urgency" },
];

/** The Gemini agent layer: explains the numbers, never changes them. */
const AGENTS: Node[] = [
  { Glyph: GlyphCoordinator, title: "Coordinator", note: "plans the run" },
  { Glyph: GlyphScout, title: "Scout", note: "confirms the scene, names the place" },
  { Glyph: GlyphHistorian, title: "Historian", note: "trends, memory, local news" },
  { Glyph: GlyphAnalyst, title: "Analyst", note: "writes the brief, checks itself" },
  { Glyph: GlyphReporter, title: "Reporter", note: "the plain-language summary" },
];

const OUTPUTS: { Glyph: Glyph; label: string }[] = [
  { Glyph: GlyphAnswer, label: "A clear answer for each use of the water" },
  { Glyph: GlyphPdf, label: "A PDF report to send" },
  { Glyph: GlyphTrace, label: "Every agent step, on the record" },
  { Glyph: GlyphOpenData, label: "Open data: STAC, CSV, GeoJSON" },
];

const STEP_S = 0.9; // seconds between one node's highlight and the next

/** An animated connector: dashes flow along it (horizontal on wide screens, vertical on phones). */
function Flow() {
  return (
    <span aria-hidden className="flex shrink-0 items-center justify-center py-1 lg:px-1 lg:py-0">
      <svg viewBox="0 0 40 8" className="hidden h-2 w-8 lg:block" fill="none">
        <line x1="0" y1="4" x2="40" y2="4" stroke="var(--border)" strokeWidth="2" />
        <line
          x1="0"
          y1="4"
          x2="40"
          y2="4"
          stroke="var(--aqua-500)"
          strokeWidth="2"
          strokeDasharray="4 6"
          className="animate-[dash-flow_1.2s_linear_infinite] motion-reduce:animate-none"
        />
      </svg>
      <svg viewBox="0 0 8 24" className="h-5 w-2 lg:hidden" fill="none">
        <line
          x1="4"
          y1="0"
          x2="4"
          y2="24"
          stroke="var(--aqua-500)"
          strokeWidth="2"
          strokeDasharray="4 6"
          className="animate-[dash-flow_1.2s_linear_infinite] motion-reduce:animate-none"
        />
      </svg>
    </span>
  );
}

function Lane({
  step,
  title,
  badge,
  nodes,
  offset = 0,
}: {
  step: string;
  title: string;
  badge: string;
  nodes: Node[];
  /** Start this lane's pulse after the other lane's (in nodes). */
  offset?: number;
}) {
  const cycle = (CORE.length + AGENTS.length) * STEP_S;
  return (
    <div className="rounded-2xl border border-border bg-card p-5 shadow-elev-1 sm:p-6">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="text-lg font-semibold tracking-tight">
          <span className="mr-2 text-primary tabular-nums">{step}</span>
          {title}
        </h3>
        <span className="rounded-full border border-border bg-secondary/60 px-2.5 py-1 text-xs font-medium">
          {badge}
        </span>
      </div>
      <ol className="mt-5 flex flex-col items-stretch lg:flex-row lg:items-center">
        {nodes.map(({ Glyph, title: name, note }, i) => (
          <li
            key={name}
            className="group flex flex-col items-stretch lg:flex-1 lg:flex-row lg:items-center"
          >
            <div
              className="flex flex-1 items-center gap-3 rounded-xl border border-border bg-background/70 p-2.5 pr-3 motion-safe:animate-[node-pulse_var(--cycle)_ease-in-out_infinite]"
              style={
                {
                  "--cycle": `${cycle}s`,
                  animationDelay: `${(offset + i) * STEP_S}s`,
                } as React.CSSProperties
              }
            >
              <Glyph className="size-11" />
              <span className="min-w-0">
                <span className="block text-sm font-semibold">{name}</span>
                <span className="block text-xs leading-snug text-muted-foreground">{note}</span>
              </span>
            </div>
            {i < nodes.length - 1 ? <Flow /> : null}
          </li>
        ))}
      </ol>
    </div>
  );
}

/**
 * The AquaLens engine, as it runs on every assessment: a deterministic core makes the numbers,
 * and five Gemini agents explain them without being able to change them.
 */
export function Engine() {
  return (
    <section aria-labelledby="engine-heading" className="border-t border-border bg-surface-1/50">
      <div className="container py-20 sm:py-28">
        <FadeIn>
          <p className="eyebrow">Inside every assessment</p>
          <h2
            id="engine-heading"
            className="mt-2 max-w-3xl text-3xl font-semibold tracking-tight text-balance sm:text-4xl"
          >
            Science makes the numbers. AI agents explain them.
          </h2>
          <p className="mt-3 max-w-2xl text-muted-foreground">
            A deterministic pipeline turns the satellite image into a score that is the same every
            time. Then five Gemini agents add context and write the explanation; they cannot change
            the score.
          </p>
        </FadeIn>

        <div className="space-y-3 mt-10">
          <FadeIn>
            <Lane
              step="1"
              title="The numbers"
              badge="Deterministic · same image, same score"
              nodes={CORE}
            />
          </FadeIn>
          <FadeIn>
            <p className="flex items-center justify-center gap-2 py-1 text-xs text-muted-foreground">
              <span
                className="size-1.5 rounded-full bg-primary motion-safe:animate-pulse"
                aria-hidden
              />
              The score is handed to the agents read-only
            </p>
          </FadeIn>
          <FadeIn>
            <Lane
              step="2"
              title="The explanation"
              badge="Gemini · explains, never decides"
              nodes={AGENTS}
              offset={CORE.length}
            />
          </FadeIn>
        </div>

        <FadeIn className="mt-8">
          <h3 className="text-sm font-semibold">Every assessment gives you</h3>
          <ul className="mt-3 grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
            {OUTPUTS.map(({ Glyph, label }) => (
              <li
                key={label}
                className="group flex lift items-center gap-3 rounded-xl border border-border bg-card p-2.5 pr-3 text-sm font-medium"
              >
                <Glyph className="size-11" />
                {label}
              </li>
            ))}
          </ul>
          <Link
            href="/methodology"
            className="mt-5 inline-flex text-sm font-medium text-primary underline-offset-4 hover:underline"
          >
            The full method: indices, scoring and every agent
          </Link>
        </FadeIn>
      </div>
    </section>
  );
}
