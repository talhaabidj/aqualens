import type { Metadata } from "next";
import Link from "next/link";

import { FadeIn } from "@/components/motion/fade-in";
import { LifecycleView } from "@/components/verified/lifecycle-view";
import { buildMetadata } from "@/lib/seo";

export const metadata: Metadata = buildMetadata({
  title: "How this service is looked after",
  description:
    "Every lifecycle stage of AquaLens after the code is written, from GitLab's own records: what the daily watches read, what the agents wrote and on whose go-ahead, what the scanners found, what was released, deployed and monitored, and the checks on the checks.",
  path: "/verified/lifecycle",
});

export default function LifecyclePage() {
  return (
    <article className="container max-w-5xl py-20">
      <FadeIn>
        <p className="eyebrow">
          <Link href="/verified" className="underline-offset-4 hover:underline">
            Verified
          </Link>{" "}
          · Lifecycle
        </p>
        <h1 className="mt-2 text-4xl font-semibold tracking-tight sm:text-5xl">
          How this service is looked after.
        </h1>
        <p className="mt-4 max-w-2xl text-lg text-muted-foreground">
          After the code is written, the data provider, the water and the dependencies keep
          changing. Agents investigate, propose and write fixes on GitLab; a person gives the
          go-ahead at every stage. This page is built once a day from GitLab&apos;s own records,
          never from anything a model wrote.
        </p>
      </FadeIn>
      <div className="mt-12">
        <LifecycleView />
      </div>
    </article>
  );
}
