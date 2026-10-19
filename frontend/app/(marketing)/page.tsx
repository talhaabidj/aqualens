import type { Metadata } from "next";

import { CitationsMarquee } from "@/components/marketing/citations";
import { CTA } from "@/components/marketing/cta";
import { Engine } from "@/components/marketing/engine";
import { Features } from "@/components/marketing/features";
import { Hero } from "@/components/marketing/hero";
import { HowItWorks } from "@/components/marketing/how-it-works";
import { ProductPreview } from "@/components/marketing/product-preview";
import { SelfCheck } from "@/components/marketing/self-check";
import { WhoItsFor } from "@/components/marketing/who-its-for";
import { buildMetadata } from "@/lib/seo";

export const metadata: Metadata = buildMetadata({
  title: "AquaLens — know which water to sample first",
  description:
    "Satellite screening for drinking-water utilities and reservoir managers: every lake and reservoir from Sentinel-2, ranked by where a lab sample would change the answer, with science that checks itself against real scenes and NOAA lab samples.",
  path: "/",
});

export default function Landing() {
  // One product, then its update: the hero and what it is built on; how it works for the user;
  // the engine every assessment runs (deterministic core + Gemini agents); a real assessment;
  // everything in the product (1.1 additions marked); the update's headline (science that checks
  // itself, live); who it is for; the call to action. Bands alternate plain and tinted.
  return (
    <>
      <Hero />
      <CitationsMarquee />
      <HowItWorks />
      <Engine />
      <ProductPreview />
      <Features />
      <SelfCheck />
      <WhoItsFor />
      <CTA />
    </>
  );
}
