import type { Metadata } from "next";

import { FadeIn } from "@/components/motion/fade-in";
import { buildMetadata } from "@/lib/seo";

export const metadata: Metadata = buildMetadata({
  title: "About",
  description:
    "AquaLens is an open-source freshwater monitoring platform with a deterministic remote-sensing core and a traceable Gemini agent workflow.",
  path: "/about",
});

export default function AboutPage() {
  return (
    <article className="container max-w-3xl py-20">
      <FadeIn>
        <p className="eyebrow">About</p>
        <h1 className="mt-2 text-4xl font-semibold tracking-tight sm:text-5xl">
          Built for the field. Built to be inspected.
        </h1>
      </FadeIn>

      <div className="space-y-8 mt-10 text-lg text-muted-foreground">
        <FadeIn as="section">
          <p>
            AquaLens helps municipalities, environmental consultants, lake managers, NGOs, and
            researchers triage freshwater monitoring work. It runs a deterministic remote-sensing
            core first (Sentinel-2 retrieval, six water-quality spectral indices, a weighted risk
            score), then a five-agent Gemini layer — Coordinator, Scout, Historian, Analyst,
            Reporter — that adds context and writes the brief and citizen-facing summary.
          </p>
        </FadeIn>

        <FadeIn as="section">
          <h2 className="text-2xl font-semibold tracking-tight text-foreground">Why it exists</h2>
          <p>
            Freshwater bodies suffer from pollution, eutrophication, and harmful algal blooms — and
            many regions can’t afford continuous in-situ monitoring. Satellite indices fill part of
            the gap, but extracting actionable insight from spectral data requires domain expertise.
            AquaLens reduces that gap by handling the pipeline end to end and producing an honest,
            advisory output the field team can act on.
          </p>
        </FadeIn>

        <FadeIn as="section">
          <h2 className="text-2xl font-semibold tracking-tight text-foreground">Project context</h2>
          <p>
            AquaLens is designed as a deployment-ready product: deterministic where numbers must be
            reproducible, agentic where context and communication matter. The repository is
            open-source under the MIT License and structured for real-world pilots in municipal,
            environmental, and enterprise workflows.
          </p>
        </FadeIn>

        <FadeIn as="section">
          <h2 className="text-2xl font-semibold tracking-tight text-foreground">Author</h2>
          <p>
            Talha Abid · GitLab{" "}
            <a
              className="text-foreground underline decoration-aqua-500 underline-offset-4"
              href="https://gitlab.com/talhaabidj1"
              rel="noreferrer"
            >
              @talhaabidj1
            </a>{" "}
            · GitHub{" "}
            <a
              className="text-foreground underline decoration-aqua-500 underline-offset-4"
              href="https://github.com/talhaabidj"
              rel="noreferrer"
            >
              @talhaabidj
            </a>
          </p>
        </FadeIn>
      </div>
    </article>
  );
}
