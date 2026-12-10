import type { Metadata } from "next";
import Link from "next/link";

import { HowItWorks } from "@/components/marketing/how-it-works";
import { FadeIn } from "@/components/motion/fade-in";
import { buildMetadata } from "@/lib/seo";

export const metadata: Metadata = buildMetadata({
  title: "About",
  description:
    "AquaLens tells drinking-water utilities and reservoir managers which water to sample first, from free Sentinel-2 images, with a science record anyone can check.",
  path: "/about",
});

export default function AboutPage() {
  return (
    <>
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
              AquaLens tells drinking-water utilities and reservoir managers which water to sample
              first. For each lake or reservoir it takes the newest Sentinel-2 image that sees the
              water, measures chlorophyll-a, turbidity and plants on the water, and places the
              result on the WHO chlorophyll alert levels. Five Gemini agents then add history and
              local context and write the brief and a public summary. They never change the score.
            </p>
          </FadeIn>

          <FadeIn as="section">
            <h2 className="text-2xl font-semibold tracking-tight text-foreground">Why it exists</h2>
            <p>
              An algal bloom can build up between two sampling rounds. Sentinel-2 sees every lake
              every few days for free, but turning its bands into a decision takes remote-sensing
              expertise most water teams do not have. AquaLens does that work and says where the
              next lab sample matters most. It does not replace the lab.
            </p>
          </FadeIn>

          <FadeIn as="section">
            <h2 className="text-2xl font-semibold tracking-tight text-foreground">
              How it is checked
            </h2>
            <p>
              Every science change is tested on reference Sentinel-2 scenes and needs a science
              owner&apos;s sign-off. The chlorophyll levels are compared with laboratory samples,
              and past scores are restated in public when the science changes. The results are on
              the{" "}
              <Link
                className="text-foreground underline decoration-aqua-500 underline-offset-4"
                href="/verified"
              >
                Verified
              </Link>{" "}
              page. AquaLens is open source under the MIT License. Its results are advisory, not
              certified water-quality results.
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
      {/* What the product does, as pictures: the same three steps as the landing page. */}
      <HowItWorks />
    </>
  );
}
