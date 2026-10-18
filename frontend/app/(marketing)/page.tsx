import type { Metadata } from "next";

import { CitationsMarquee } from "@/components/marketing/citations";
import { CTA } from "@/components/marketing/cta";
import { Engine } from "@/components/marketing/engine";
import { Features } from "@/components/marketing/features";
import { Hero } from "@/components/marketing/hero";
import { HowItWorks } from "@/components/marketing/how-it-works";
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
  // The answer and real lakes first; how it works; the engine every assessment runs (deterministic
  // core + Gemini agents); everything in the product, original and new; who it is for; the proof
  // that the science stays right. The full method is on /methodology.
  return (
    <>
      <Hero />
      <HowItWorks />
      <Engine />
      <Features />
      <WhoItsFor />
      <SelfCheck />
      <CitationsMarquee />
      <CTA />
    </>
  );
}
