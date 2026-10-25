import type { Metadata } from "next";
import Link from "next/link";
import { ArrowUpRight } from "lucide-react";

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
        <p className="eyebrow">Earth Truth</p>
        <h1 className="mt-2 text-4xl font-semibold tracking-tight sm:text-5xl">
          This service checks its own science.
        </h1>
        <p className="mt-4 max-w-2xl text-lg text-muted-foreground">
          A water-quality score is only useful if the science behind it is right today, not just the
          day it was written. So the running service re-scores real satellite scenes with the exact
          code that scores yours, and shows you the result, including what is still wrong.
        </p>
        <ul className="space-y-1.5 mt-6 max-w-2xl rounded-xl border border-border bg-card p-5 text-sm">
          <li>
            <span className="font-medium">Every change is tested</span> on real satellite photos of
            lakes, rivers and land before it ships.
          </li>
          <li>
            <span className="font-medium">Results are compared with lab tests</span> of the same
            water on the same days.
          </li>
          <li>
            <span className="font-medium">A person approves</span> every change to the science, and
            past results it changes are corrected in public.
          </li>
        </ul>
        <p className="mt-3 text-xs text-muted-foreground">
          The evidence for each line follows: for scientists, then for engineers.
        </p>
      </FadeIn>
      <div className="mt-12">
        <VerifiedView />
      </div>
      <FadeIn>
        <aside className="mt-16 rounded-xl border border-border bg-card p-6">
          <p className="eyebrow">After the code is written</p>
          <h2 className="mt-1 text-xl font-semibold tracking-tight">
            How this service is looked after
          </h2>
          <p className="mt-2 max-w-2xl text-sm text-muted-foreground">
            Every lifecycle stage&apos;s last run, what waits for a person, the incidents on record
            and the pipelines&apos; footprint, built once a day from GitLab&apos;s own records.
          </p>
          <Link
            href="/verified/lifecycle"
            className="mt-3 inline-flex items-center gap-1 text-sm text-primary underline-offset-4 hover:underline"
          >
            See the nine stages <ArrowUpRight className="size-3.5" aria-hidden />
          </Link>
        </aside>
      </FadeIn>
    </article>
  );
}
