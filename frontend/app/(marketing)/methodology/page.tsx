import type { Metadata } from "next";

import {
  GlyphAgents,
  GlyphGauge,
  GlyphSatelliteImage,
  GlyphSpectralBands,
  GlyphWaterMap,
} from "@/components/art/glyphs";
import { Workflow } from "@/components/marketing/workflow";
import { FadeIn } from "@/components/motion/fade-in";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { INDEX_FACTS, ROLE_LABEL, SCIENCE, points, readableFormula } from "@/lib/science";
import { buildMetadata } from "@/lib/seo";

export const metadata: Metadata = buildMetadata({
  title: "Methodology",
  description:
    "How AquaLens scores water from Sentinel-2: the scene it takes, the water test, the median indices, the WHO chlorophyll levels and the weights, and what the Gemini agents may and may not do.",
  path: "/methodology",
});

const WEIGHTS = [
  { name: "NDCI (chlorophyll-a)", w: SCIENCE.weights.ndci, range: SCIENCE.ranges.ndci },
  { name: "NDTI (turbidity)", w: SCIENCE.weights.ndti, range: SCIENCE.ranges.ndti },
  { name: "NDVI over the water (plants)", w: SCIENCE.weights.ndvi, range: SCIENCE.ranges.ndvi },
];

const [A, B, C] = SCIENCE.chlorophyll.mishra_2012 as [number, number, number];
const [WHO1, WHO2] = SCIENCE.chlorophyll.who_alert_levels_ug_l as [number, number];
/** The fewest scored pixels, as an area (10 m pixels). */
const MIN_WATER_HA = (SCIENCE.min_water_pixels * SCIENCE.pixel_area_m2) / 10_000;
const bandList = (bands: string[]) =>
  `${bands.slice(0, -1).join(", ")} and ${bands[bands.length - 1]}`;

function Code({ children }: { children: React.ReactNode }) {
  return (
    <code className="rounded-xs bg-muted px-1.5 py-0.5 font-mono text-xs text-foreground">
      {children}
    </code>
  );
}

/** The method in five plain steps, for readers who stop here (QA doc 28). */
const IN_SHORT = [
  {
    Glyph: GlyphSatelliteImage,
    text: "Find the newest satellite photo that sees the water clearly.",
  },
  {
    Glyph: GlyphWaterMap,
    text: "Find the water in it, leaving out land, cloud and the shoreline.",
  },
  {
    Glyph: GlyphSpectralBands,
    text: "Read its colour: green means algae, brown means mud, leaves mean plants.",
  },
  {
    Glyph: GlyphGauge,
    text: "Place the algae on the WHO alert levels: Low, Medium or High, as a 0–100 score.",
  },
  {
    Glyph: GlyphAgents,
    text: "AI agents add history and write the summary; they cannot change the result.",
  },
];

export default function MethodologyPage() {
  return (
    <>
      <article className="container max-w-3xl py-20">
        <FadeIn>
          <p className="eyebrow">Methodology</p>
          <h1 className="mt-2 text-4xl font-semibold tracking-tight sm:text-5xl">
            How AquaLens reads water from space.
          </h1>
          <p className="mt-4 max-w-2xl text-lg text-muted-foreground">
            Two parts work in turn. A deterministic core takes a Sentinel-2 image of the area, finds
            the water in it, measures chlorophyll, turbidity and plants on the water, and turns them
            into a 0–100 score. The same image always gives the same score, and it is unit-tested.
            Then five Gemini agents add context and write the brief and the public summary. They
            never change the score. Every step is recorded.
          </p>
        </FadeIn>

        <FadeIn>
          <section
            aria-labelledby="short-heading"
            className="mt-10 rounded-2xl border border-border bg-card p-6"
          >
            <h2 id="short-heading" className="text-lg font-semibold tracking-tight">
              In short
            </h2>
            <ol className="space-y-3 mt-4">
              {IN_SHORT.map(({ Glyph, text }, i) => (
                <li key={text} className="flex items-center gap-3 text-sm">
                  <Glyph className="size-10 shrink-0" />
                  <span>
                    <span className="font-semibold text-primary">{i + 1}</span> {text}
                  </span>
                </li>
              ))}
            </ol>
          </section>
        </FadeIn>

        <FadeIn>
          <section className="space-y-4 mt-14">
            <h2 className="text-2xl font-semibold tracking-tight">The image</h2>
            <p className="text-muted-foreground">
              AquaLens searches the Microsoft Planetary Computer for <Code>sentinel-2-l2a</Code>{" "}
              scenes that cover the area within the chosen dates and have under{" "}
              {SCIENCE.default_max_cloud_cover}% cloud over the whole scene (you can change the
              limit). A scene is about 110 km across, so its cloud figure says little about one
              lake: AquaLens reads the scene&apos;s own cloud map (the SCL band) over the area and
              takes the <strong className="text-foreground">newest</strong> scene with a clear view
              of it. When every scene is cloud over the area, there is no score, and the page says
              so.
            </p>
            <p className="text-muted-foreground">
              Pixels the SCL marks as cloud, cloud shadow or thin cirrus (classes{" "}
              {SCIENCE.cloud_scl_classes.join(", ")}) are removed. How much of the water that leaves
              is reported as confidence, not added to the score. Bands{" "}
              {bandList(SCIENCE.bands_read)} are read as Cloud-Optimized GeoTIFFs, clipped to the
              area, with the 20 m bands aligned to the 10 m grid.
            </p>
            <p className="text-muted-foreground">
              The monthly trend on a water body&apos;s page works differently: for each month it
              takes the scene with the least cloud that sees the water.
            </p>
          </section>
        </FadeIn>

        <FadeIn>
          <section className="space-y-4 mt-14">
            <h2 className="text-2xl font-semibold tracking-tight">Finding the water</h2>
            <p className="text-muted-foreground">
              A pixel is water when <Code>NDWI &gt; {SCIENCE.water_test.ndwi_above}</Code> and{" "}
              <Code>MNDWI &gt; {SCIENCE.water_test.mndwi_above}</Code>. Each test alone mistakes
              some land for water (NDWI some roofs and shadow, MNDWI some bright soils); together
              they keep open water. A water pixel next to land mixes both, which reads as extra
              chlorophyll at every shore, so those pixels are left out unless fewer than{" "}
              {SCIENCE.min_water_pixels} would remain (a river reach or a small pond). Each index is
              then the <strong className="text-foreground">median</strong> over the scored pixels,
              which a few glinting or mixed pixels cannot move. A pixel where one of an index&apos;s
              bands reads at or below zero (very dark water, under the sensor&apos;s floor) is left
              out of that index, because the ratio there is exactly +1 or −1 whatever the water
              holds.
            </p>
            <p className="text-muted-foreground">
              Fewer than {SCIENCE.min_water_pixels} scored water pixels ({MIN_WATER_HA} ha) is too
              little to score: the assessment says so, and no alert or sampling advice is based on
              it.
            </p>
          </section>
        </FadeIn>

        <FadeIn>
          <section className="space-y-4 mt-14">
            <h2 className="text-2xl font-semibold tracking-tight">The six indices</h2>
            <p className="text-muted-foreground">
              Each is a normalised ratio of two or more bands, computed per pixel. Three enter the
              score; two decide where the water is; one is shown for reference.
            </p>
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              {INDEX_FACTS.map((idx) => (
                <Card key={idx.key}>
                  <CardHeader className="gap-2">
                    <div className="flex items-center justify-between gap-2">
                      <CardTitle className="text-base">{idx.name}</CardTitle>
                      <Badge variant="aqua">{idx.key}</Badge>
                    </div>
                    <p className="text-xs text-muted-foreground">
                      {ROLE_LABEL[idx.role]} · {idx.bands.join(" · ")}
                      {idx.reference ? ` · ${idx.reference}` : ""}
                    </p>
                  </CardHeader>
                  <CardContent>
                    <p className="font-mono text-sm">{readableFormula(idx.expr)}</p>
                    <p className="mt-2 text-sm text-muted-foreground">{idx.what}</p>
                  </CardContent>
                </Card>
              ))}
            </div>
          </section>
        </FadeIn>

        <FadeIn>
          <section className="space-y-4 mt-14">
            <h2 className="text-2xl font-semibold tracking-tight">The score</h2>
            <p className="text-muted-foreground">
              The score is the larger of two readings of the same water, so either can raise it and
              neither can hide the other.
            </p>
            <div className="rounded-md border border-border bg-card p-5">
              <h3 className="font-semibold">1. Chlorophyll on the WHO alert levels</h3>
              <p className="mt-2 text-sm text-muted-foreground">
                Chlorophyll-a is estimated from NDCI with Mishra &amp; Mishra (2012):
              </p>
              <p className="mt-2 font-mono text-sm">
                Chl-a (µg/L) = {A} + {B}·NDCI + {C}·NDCI²
              </p>
              <p className="mt-2 text-sm text-muted-foreground">
                It is placed on the WHO (2021) recreational alert levels: {WHO1} µg/L (alert level
                1) is where medium starts, {WHO2} µg/L (alert level 2) where high starts, and{" "}
                {SCIENCE.chlorophyll.top_of_scale_ug_l} µg/L the top of the scale. This is the part
                a laboratory can check; the Verified page shows how it compares with lab samples.
              </p>
            </div>
            <div className="rounded-md border border-border bg-card p-5">
              <h3 className="font-semibold">2. Weighted indices</h3>
              <p className="mt-2 text-sm text-muted-foreground">
                Each index is scaled from 0 to 1 across its range, then weighted. Turbidity or
                plants can raise the score above the chlorophyll reading; they never lower it.
              </p>
              <dl className="mt-3 grid grid-cols-1 gap-2">
                {WEIGHTS.map((row) => (
                  <div
                    key={row.name}
                    className="flex flex-wrap items-center justify-between gap-x-3 rounded-xs border border-border bg-surface-1 px-3 py-2 text-sm"
                  >
                    <dt>{row.name}</dt>
                    <dd className="font-mono text-muted-foreground">
                      {row.w.toFixed(3)} · range {row.range[0]} to {row.range[1]}
                    </dd>
                  </div>
                ))}
              </dl>
            </div>
            <p className="text-muted-foreground">
              Verified field observations (from the operator or an organisation&apos;s API key) add
              up to {points(SCIENCE.evidence_bonus_max)} points. On a public service, anonymous ones
              are kept but do not move the score until the operator confirms them. The result is
              clamped to 0–100. Below {points(SCIENCE.levels.medium_from)} is low, below{" "}
              {points(SCIENCE.levels.high_from)} medium, the rest high. Urgency follows the level
              and the latest observation: algae seen, {SCIENCE.urgency.dead_fish_at_least} or more
              dead fish or {SCIENCE.urgency.complaints_at_least} or more complaints raise it.
            </p>
          </section>
        </FadeIn>

        <FadeIn>
          <section className="space-y-4 mt-14">
            <h2 className="text-2xl font-semibold tracking-tight">Confidence</h2>
            <p className="text-muted-foreground">
              Confidence says how well the satellite saw the water. It never changes the score. It
              starts at high and drops one step for each of: more than{" "}
              {Math.round(SCIENCE.confidence.cloud_share_above * 100)}% of the area under cloud;
              short-wave infrared over the water above {SCIENCE.confidence.glint_swir_above} (sun
              glint, haze or a surface film); only shoreline pixels to score; and a{" "}
              {SCIENCE.confidence.interval_percent}% interval on the score wider than{" "}
              {points(SCIENCE.confidence.interval_width_above)} points (from resampling the pixels).
              One problem gives medium, two or more low.
            </p>
            <p className="text-muted-foreground">
              That pixel interval is narrow because neighbouring pixels are alike. Lab tests are the
              real check: on {SCIENCE.confidence.lab_rms_samples} lab samples from western Lake
              Erie, the algae part of the score was within{" "}
              {Math.round(SCIENCE.confidence.lab_rms_points)} points of the lab on{" "}
              {Math.round(SCIENCE.confidence.lab_within_rms_share * 100)}% of them and read{" "}
              {Math.abs(Math.round(SCIENCE.confidence.lab_bias_points))} points low on average, so
              each result shows that figure as its lab-checked accuracy. The level says where to
              sample first; it is not a lab result.
            </p>
          </section>
        </FadeIn>

        <FadeIn>
          <section className="space-y-4 mt-14">
            <h2 className="text-2xl font-semibold tracking-tight">What the agents may do</h2>
            <p className="text-muted-foreground">
              Once the score is set, five Gemini agents take the result: they choose which
              specialists run, name the place, add history and local reporting, and write the brief
              and the public summary. Each works under a written brief and a structured output that
              forbids overclaiming. None can change the score, level or urgency.
            </p>
            <p className="text-muted-foreground">
              Every step is kept in the assessment&apos;s trace (Agent decisions). When an agent
              fails, the failure stays in the trace and a deterministic text takes its place, so
              every assessment still has a brief and a summary.
            </p>
          </section>
        </FadeIn>
      </article>
      <Workflow />
    </>
  );
}
