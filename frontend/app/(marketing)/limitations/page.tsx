import type { Metadata } from "next";

import { FadeIn } from "@/components/motion/fade-in";
import { buildMetadata } from "@/lib/seo";

export const metadata: Metadata = buildMetadata({
  title: "Limitations",
  description:
    "AquaLens is an advisory tool. It does not certify water safety, detect toxins, or replace laboratory testing.",
  path: "/limitations",
});

const ITEMS = [
  {
    title: "Not certified.",
    body: "AquaLens does not produce certified water-quality results. Spectral indices are statistical proxies for water-quality parameters; certification requires accredited laboratory analysis.",
  },
  {
    title: "No toxin detection.",
    body: "AquaLens does not detect cyanotoxins, heavy metals, or pathogens. Bloom-related indices are precursor signals, not toxin measurements.",
  },
  {
    title: "Scene age and cloud cover.",
    body: "Sentinel-2 revisit time is 5 days at the equator and varies elsewhere. A high-cloud day means the latest usable scene may be a week or two old. The newest scene that sees the water is used even when cloud hides part of it; confidence then drops, and every report shows the capture date and cloud percentage.",
  },
  {
    title: "Mixed pixels.",
    body: "Water pixels next to the shore are left out, but shallow vegetation and sediment plumes still mix into some of the rest. Treat a single pixel with scepticism; the median over the water is more robust.",
  },
  {
    title: "Field evidence required.",
    body: "Remote sensing never replaces field sampling. AquaLens prioritises where to sample. The final assessment still requires a wet-lab measurement.",
  },
  {
    title: "Advisory only.",
    body: "Every report carries an advisory disclaimer. Don’t use AquaLens to make public-safety decisions on its own.",
  },
];

export default function LimitationsPage() {
  return (
    <article className="container max-w-3xl py-20">
      <FadeIn>
        <p className="eyebrow">Limitations</p>
        <h1 className="mt-2 text-4xl font-semibold tracking-tight sm:text-5xl">
          What AquaLens is not.
        </h1>
        <p className="mt-4 max-w-2xl text-lg text-muted-foreground">
          We’d rather under-promise than over-claim. AquaLens is built to help field teams decide
          where to sample first — not to replace the chemistry that comes after.
        </p>
      </FadeIn>

      <div className="space-y-4 mt-12">
        {ITEMS.map((item) => (
          <FadeIn key={item.title}>
            <section className="rounded-md border border-border bg-card p-6">
              <h2 className="text-xl font-semibold tracking-tight">{item.title}</h2>
              <p className="mt-2 text-muted-foreground">{item.body}</p>
            </section>
          </FadeIn>
        ))}
      </div>
    </article>
  );
}
