import type { Metadata } from "next";

import { FadeIn } from "@/components/motion/fade-in";
import {
  GlyphAlert,
  GlyphCalendar,
  GlyphConfidence,
  GlyphLab,
  GlyphSampleFirst,
  GlyphUtility,
} from "@/components/art/glyphs";
import { buildMetadata } from "@/lib/seo";

export const metadata: Metadata = buildMetadata({
  title: "Limitations",
  description:
    "What a satellite can and cannot tell you about a lake: AquaLens sees algae, mud and plants, not bacteria or toxins, and it does not replace a water test.",
  path: "/limitations",
});

const ITEMS = [
  {
    Glyph: GlyphLab,
    title: "Does Low mean the water is clean?",
    body: "No. From space AquaLens sees algae, mud and floating plants. Bacteria, parasites, toxins and dissolved chemicals are invisible to a satellite; only a water sample finds them.",
  },
  {
    Glyph: GlyphAlert,
    title: "Does it detect algae toxins?",
    body: "No. It sees the green of algae, which often comes before toxins. A bloom it flags still needs a lab test to say whether it is toxic.",
  },
  {
    Glyph: GlyphCalendar,
    title: "How old is the photo?",
    body: "Sentinel-2 passes about every five days, and cloud can hide the water, so the newest clear photo can be a week or two old. Every result shows its date.",
  },
  {
    Glyph: GlyphConfidence,
    title: "Can it check small ponds and narrow rivers?",
    body: "Only where it sees at least half a hectare of clear water (about 70 by 70 metres). Water next to the shore mixes with the land, so small or narrow water is read less surely, and the result says how sure it is.",
  },
  {
    Glyph: GlyphConfidence,
    title: "Why can a lake read High one month and Low the next?",
    body: "On very clear, dark water the algae signal is faint, so a small difference in how each photo is corrected for haze can move the reading a long way. The open water of Lake Titicaca's Puno Bay read High, Low, High and Low in four photos in 2026 while its inner bay read the same each time. Look at several months together, and trust a lab sample over any single photo.",
  },
  {
    Glyph: GlyphSampleFirst,
    title: "Can it replace water testing?",
    body: "No. It tells you where a test would tell you most, so a limited lab budget goes further.",
  },
  {
    Glyph: GlyphUtility,
    title: "Who decides whether water is safe?",
    body: "The people responsible for the water, under local rules. AquaLens gives advice, not a certificate.",
  },
];

export default function LimitationsPage() {
  return (
    <article className="container max-w-3xl py-20">
      <FadeIn>
        <p className="eyebrow">Limitations</p>
        <h1 className="mt-2 text-4xl font-semibold tracking-tight sm:text-5xl">
          What AquaLens can and can&apos;t tell you.
        </h1>
        <p className="mt-4 max-w-2xl text-lg text-muted-foreground">
          It reads the colour of water from space. That is useful, and it has limits.
        </p>
      </FadeIn>

      <div className="space-y-4 mt-12">
        {ITEMS.map((item) => (
          <FadeIn key={item.title}>
            <section className="flex gap-4 rounded-md border border-border bg-card p-6">
              <item.Glyph className="size-12 shrink-0" />
              <div>
                <h2 className="text-xl font-semibold tracking-tight">{item.title}</h2>
                <p className="mt-2 text-muted-foreground">{item.body}</p>
              </div>
            </section>
          </FadeIn>
        ))}
      </div>
    </article>
  );
}
