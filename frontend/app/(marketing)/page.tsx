import type { Metadata } from "next";

import { CitationsMarquee } from "@/components/marketing/citations";
import { CTA } from "@/components/marketing/cta";
import { Hero } from "@/components/marketing/hero";
import { IndicesShowcase } from "@/components/marketing/indices-showcase";
import { SelfCheck } from "@/components/marketing/self-check";
import { WhoItsFor } from "@/components/marketing/who-its-for";
import { Workflow } from "@/components/marketing/workflow";
import { buildMetadata } from "@/lib/seo";

export const metadata: Metadata = buildMetadata({
  title: "AquaLens — know which water to sample first",
  description:
    "Satellite screening for drinking-water utilities and reservoir managers: every lake and reservoir from Sentinel-2, ranked by where a lab sample would change the answer, with science that checks itself against real scenes and NOAA lab samples.",
  path: "/",
});

export default function Landing() {
  // Who it is for and why first, then the proof that the science stays right, then how it works.
  // The agent layer is described on /methodology.
  return (
    <>
      <Hero />
      <WhoItsFor />
      <SelfCheck />
      <Workflow />
      <IndicesShowcase />
      <CitationsMarquee />
      <CTA />
    </>
  );
}
