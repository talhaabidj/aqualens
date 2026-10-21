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
  title: "AquaLens — is the water OK today?",
  description:
    "Check any lake or reservoir from space in about a minute: what its newest satellite photo means for swimming, pets, fishing and drinking water, and where a lab sample would tell water managers most. Free, no account.",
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
