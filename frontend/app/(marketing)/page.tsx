import type { Metadata } from "next";

import { CitationsMarquee } from "@/components/marketing/citations";
import { CTA } from "@/components/marketing/cta";
import { Features } from "@/components/marketing/features";
import { Hero } from "@/components/marketing/hero";
import { HowItWorks } from "@/components/marketing/how-it-works";
import { ProductPreview } from "@/components/marketing/product-preview";
import { SelfCheck } from "@/components/marketing/self-check";
import { WhoItsFor } from "@/components/marketing/who-its-for";
import { buildMetadata } from "@/lib/seo";

export const metadata: Metadata = buildMetadata({
  // buildMetadata adds " · AquaLens", so the name is not repeated here.
  title: "Satellite water check for any lake",
  description:
    "Check any lake from space, free, no account. AquaLens turns its newest satellite image into plain advice for swimming, pets, fishing and drinking water.",
  path: "/",
});

export default function Landing() {
  // For a first-time visitor (QA doc 28): the everyday question and the answer; how it works in
  // three steps; a real assessment; what the product does, in plain words; how the science is
  // checked (live); who it is for; the call to action. The engine (deterministic core + Gemini
  // agents) is explained on /methodology. Bands alternate plain and tinted.
  return (
    <>
      <Hero />
      <CitationsMarquee />
      <HowItWorks />
      <ProductPreview />
      <Features />
      <SelfCheck />
      <WhoItsFor />
      <CTA />
    </>
  );
}
