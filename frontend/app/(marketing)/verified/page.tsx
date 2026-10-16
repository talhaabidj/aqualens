import type { Metadata } from "next";

import { FadeIn } from "@/components/motion/fade-in";
import { VerifiedView } from "@/components/verified/verified-view";
import { buildMetadata } from "@/lib/seo";

export const metadata: Metadata = buildMetadata({
  title: "Verified science",
  description:
    "Every AquaLens build re-runs its production science on real Sentinel-2 reference scenes and publishes the result: physics checks, known issues and every restated assessment.",
  path: "/verified",
});

export default function VerifiedPage() {
  return (
    <article className="container max-w-5xl py-20">
      <FadeIn>
        <p className="font-mono text-2xs tracking-wider text-muted-foreground uppercase">
          Earth Truth
        </p>
        <h1 className="mt-2 font-display text-4xl tracking-tight sm:text-5xl">
          This service checks its own science.
        </h1>
        <p className="mt-4 max-w-2xl text-lg text-muted-foreground">
          A water-quality score is only useful if the science behind it is right today, not just the
          day it was written. So the running service re-scores real satellite scenes with the exact
          code that scores yours, and shows you the result, including what is still wrong.
        </p>
      </FadeIn>
      <div className="mt-12">
        <VerifiedView />
      </div>
    </article>
  );
}
