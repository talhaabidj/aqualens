import type { ComponentType } from "react";

import {
  GlyphAgents,
  GlyphAlert,
  GlyphCalendar,
  GlyphConfidence,
  GlyphFieldObservation,
  GlyphGauge,
  GlyphPicture,
  GlyphSampleFirst,
  GlyphWaterMap,
} from "@/components/art/glyphs";
import { FadeIn } from "@/components/motion/fade-in";
import { Stagger, StaggerItem } from "@/components/motion/stagger";

type Feature = {
  Glyph: ComponentType<{ className?: string }>;
  title: string;
  text: string;
};
type Group = { name: string; lead: string; items: Feature[] };

/** One product, by what you do with it. How it is checked is the next section (SelfCheck). */
const GROUPS: Group[] = [
  {
    name: "See",
    lead: "The water, as the satellite sees it.",
    items: [
      {
        Glyph: GlyphWaterMap,
        title: "Any lake on a map",
        text: "Search, paste coordinates or tap a lake; its outline is traced for you.",
      },
      {
        Glyph: GlyphPicture,
        title: "The real picture",
        text: "The satellite photo the answer comes from, with the area that was checked.",
      },
      {
        Glyph: GlyphCalendar,
        title: "12 months from space",
        text: "A clear photo of each month, so you see the season, not one day.",
      },
    ],
  },
  {
    name: "Understand",
    lead: "What the photo means, in plain words.",
    items: [
      {
        Glyph: GlyphGauge,
        title: "Low, Medium or High",
        text: "Where the water sits on the WHO's algae alert levels.",
      },
      {
        Glyph: GlyphAgents,
        title: "A summary in plain words",
        text: "Written by five AI agents, which explain the result but never change it.",
      },
      {
        Glyph: GlyphConfidence,
        title: "How sure it is",
        text: "How much of the water the satellite could see through the cloud.",
      },
    ],
  },
  {
    name: "Act",
    lead: "What to do next, and who to tell.",
    items: [
      {
        Glyph: GlyphSampleFirst,
        title: "Where to sample first",
        text: "For water managers: the lakes where a lab test would tell you most.",
      },
      {
        Glyph: GlyphFieldObservation,
        title: "Say what you saw",
        text: "Green water, a smell, scum or dead fish at the water, added to the result.",
      },
      {
        Glyph: GlyphAlert,
        title: "Alerts",
        text: "A browser or email alert when a lake you watch changes level.",
      },
    ],
  },
];

/** Everything AquaLens does, in plain words, by what you do with it. */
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
            From a satellite photo to what you do next.
          </h2>
          <p className="mt-3 max-w-2xl text-muted-foreground">
            For the people who use the water, and the teams who look after it.
          </p>
        </FadeIn>

        <div className="mt-10 grid grid-cols-1 gap-4 lg:grid-cols-3">
          {GROUPS.map((group) => (
            <FadeIn key={group.name}>
              <section
                aria-label={group.name}
                className="h-full rounded-2xl border border-border bg-card p-5 shadow-elev-1 sm:p-6"
              >
                <h3 className="text-xl font-semibold tracking-tight">{group.name}</h3>
                <p className="text-sm text-muted-foreground">{group.lead}</p>
                <Stagger className="space-y-1 mt-4">
                  {group.items.map(({ Glyph, title, text }) => (
                    <StaggerItem key={title}>
                      <div className="group flex items-center gap-4 rounded-xl p-2 transition-colors hover:bg-secondary/50">
                        <Glyph className="size-12" />
                        <div className="min-w-0">
                          <p className="text-sm font-semibold">{title}</p>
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
