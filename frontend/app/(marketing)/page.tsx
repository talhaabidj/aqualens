import type { Metadata } from "next";

import { CitationsMarquee } from "@/components/marketing/citations";
import { CTA } from "@/components/marketing/cta";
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
  // The answer and real lakes first, how it works, who it is for and why, then the proof that the
  // science stays right. The agent pipeline and the spectral indices are on /methodology.
  return (
    <>
      <Hero />
      <HowItWorks />
      <WhoItsFor />
      <SelfCheck />
      <CitationsMarquee />
      <CTA />
    </>
  );
}
