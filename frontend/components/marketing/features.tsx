import type { ComponentType } from "react";

import {
  GlyphAgents,
  GlyphAlert,
  GlyphCalendar,
  GlyphConfidence,
  GlyphCorrection,
  GlyphFieldObservation,
  GlyphFootprint,
  GlyphGauge,
  GlyphLab,
  GlyphOpenData,
  GlyphPdf,
  GlyphPicture,
  GlyphSampleFirst,
  GlyphSelfCheck,
  GlyphTrace,
  GlyphWaterMap,
} from "@/components/art/glyphs";
import { FadeIn } from "@/components/motion/fade-in";
import { Stagger, StaggerItem } from "@/components/motion/stagger";

type Feature = {
  Glyph: ComponentType<{ className?: string }>;
  title: string;
  text: string;
  isNew?: boolean;
};
type Group = { name: string; lead: string; items: Feature[] };

/** One product, by what you do with it. `isNew`: added in AquaLens 1.1 (October 2026). */
const GROUPS: Group[] = [
  {
    name: "See",
    lead: "The water, as the satellite sees it.",
    items: [
      {
        Glyph: GlyphWaterMap,
        title: "Any water on a map",
        text: "Search, paste coordinates or tap; the shoreline is traced for you.",
      },
      {
        Glyph: GlyphPicture,
        title: "The real picture",
        text: "Each lake's Sentinel-2 image, with the outline that was scored.",
        isNew: true,
      },
      {
        Glyph: GlyphCalendar,
        title: "12 months from space",
        text: "The clearest image of each month, scored like an assessment.",
        isNew: true,
      },
    ],
  },
  {
    name: "Understand",
    lead: "What the image means, in plain words.",
    items: [
      {
        Glyph: GlyphGauge,
        title: "A 0–100 risk score",
        text: "Six spectral indices, scored the same way every time.",
      },
      {
        Glyph: GlyphAgents,
        title: "Five Gemini agents",
        text: "History, local news and a checked, plain-language explanation.",
      },
      {
        Glyph: GlyphConfidence,
        title: "How sure it is",
        text: "How much clear water the satellite saw, beside every result.",
        isNew: true,
      },
      {
        Glyph: GlyphPdf,
        title: "A PDF report",
        text: "The result, the reasoning and the agent trace, ready to send.",
      },
    ],
  },
  {
    name: "Act",
    lead: "Where to go, and who to tell.",
    items: [
      {
        Glyph: GlyphSampleFirst,
        title: "Where to sample first",
        text: "Lakes ranked by where a lab sample would change the answer.",
        isNew: true,
      },
      {
        Glyph: GlyphFieldObservation,
        title: "Field observations",
        text: "What someone saw at the water re-scores the assessment.",
      },
      {
        Glyph: GlyphAlert,
        title: "Alerts",
        text: "Browser and email alerts when a watched lake changes level.",
        isNew: true,
      },
      {
        Glyph: GlyphOpenData,
        title: "Open data",
        text: "STAC, CSV, GeoJSON and a GEMS/Water export for SDG 6.3.2.",
        isNew: true,
      },
    ],
  },
  {
    name: "Trust",
    lead: "Science you can check.",
    items: [
      {
        Glyph: GlyphSelfCheck,
        title: "Science that checks itself",
        text: "Real Sentinel-2 scenes re-scored by the live code on every change.",
        isNew: true,
      },
      {
        Glyph: GlyphLab,
        title: "Checked against the lab",
        text: "Lab samples from Lake Erie and lakes worldwide, published as they came out.",
        isNew: true,
      },
      {
        Glyph: GlyphCorrection,
        title: "Corrections in public",
        text: "When the science changes a score, every past result is restated.",
        isNew: true,
      },
      {
        Glyph: GlyphTrace,
        title: "Every step on the record",
        text: "What each agent did, and why, kept with the assessment.",
      },
      {
        Glyph: GlyphFootprint,
        title: "Its own footprint",
        text: "Carbon, energy and water of every assessment, measured.",
        isNew: true,
      },
    ],
  },
];

function NewPill() {
  return (
    <span className="rounded-full bg-primary px-2 py-0.5 text-xs font-semibold text-primary-foreground">
      New in 1.1
    </span>
  );
}

/** Everything AquaLens does, as one product; what version 1.1 added is marked in place. */
export function Features() {
  return (
    <section aria-labelledby="features-heading" className="border-t border-border bg-surface-1/50">
      <div className="container py-20 sm:py-28">
        <FadeIn>
          <p className="eyebrow">Everything in AquaLens</p>
          <h2
            id="features-heading"
            className="mt-2 max-w-3xl text-3xl font-semibold tracking-tight text-balance sm:text-4xl"
          >
            One product, from the satellite to the sample.
          </h2>
          <p className="mt-3 flex max-w-2xl flex-wrap items-center gap-2 text-muted-foreground">
            What version 1.1 added this October is marked <NewPill />
          </p>
        </FadeIn>

        <div className="mt-10 grid grid-cols-1 gap-4 lg:grid-cols-2">
          {GROUPS.map((group) => (
            <FadeIn key={group.name}>
              <section
                aria-label={group.name}
                className="h-full rounded-2xl border border-border bg-card p-5 shadow-elev-1 sm:p-6"
              >
                <h3 className="text-xl font-semibold tracking-tight">{group.name}</h3>
                <p className="text-sm text-muted-foreground">{group.lead}</p>
                <Stagger className="space-y-1 mt-4">
                  {group.items.map(({ Glyph, title, text, isNew }) => (
                    <StaggerItem key={title}>
                      <div className="group flex items-center gap-4 rounded-xl p-2 transition-colors hover:bg-secondary/50">
                        <Glyph className="size-12" />
                        <div className="min-w-0">
                          <p className="flex flex-wrap items-center gap-2 text-sm font-semibold">
                            {title}
                            {isNew ? <NewPill /> : null}
                          </p>
                          <p className="text-sm text-muted-foreground">{text}</p>
                        </div>
                      </div>
                    </StaggerItem>
                  ))}
                </Stagger>
              </section>
            </FadeIn>
          ))}
        </div>
      </div>
    </section>
  );
}
