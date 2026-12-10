import Link from "next/link";
import { ArrowRight } from "lucide-react";

import { LiveLakes } from "@/components/marketing/live-lakes";
import { Button } from "@/components/ui/button";

export function Hero() {
  return (
    <section className="relative isolate overflow-hidden">
      <div className="absolute inset-0 -z-10 grid-bg opacity-60" aria-hidden />
      <div
        className="absolute inset-x-0 -top-32 -z-10 mx-auto h-[600px] w-[700px] max-w-full rounded-full bg-aqua-500/20 blur-[120px]"
        aria-hidden
      />

      <div className="relative container flex flex-col items-center pt-10 pb-16 text-center sm:pt-16 sm:pb-24 lg:pt-20">
        <div className="mb-5 inline-flex animate-page-in items-center gap-2 rounded-full border border-border bg-card px-3 py-1 text-xs font-medium text-muted-foreground shadow-elev-1 [animation-fill-mode:both] motion-reduce:animate-none">
          <span className="size-1.5 animate-pulse rounded-full bg-risk-low" />
          Free · no account · an answer in about a minute
        </div>

        <h1
          className="max-w-5xl animate-page-in text-[2.25rem] leading-[1.08] font-semibold tracking-tight text-balance [animation-fill-mode:both] motion-reduce:animate-none sm:text-4xl lg:text-[3.5rem]"
          style={{ animationDelay: "80ms" }}
        >
          Satellites watch every lake.{" "}
          <span className="block bg-linear-to-br from-aqua-300 via-aqua-500 to-aqua-700 bg-clip-text text-transparent">
            Now you can, too.
          </span>
        </h1>

        <p
          className="mt-4 max-w-2xl animate-page-in text-base text-balance text-muted-foreground [animation-fill-mode:both] motion-reduce:animate-none sm:text-lg"
          style={{ animationDelay: "160ms" }}
        >
          Pick any lake or reservoir. AquaLens reads its newest satellite image and tells you, in
          plain words, what it means for swimming, pets, fishing and drinking water, and how sure it
          is.
        </p>

        <div
          className="mt-6 flex animate-page-in flex-wrap items-center justify-center gap-3 [animation-fill-mode:both] motion-reduce:animate-none"
          style={{ animationDelay: "220ms" }}
        >
          <Button asChild size="lg">
            <Link href="/monitor" className="group">
              Check a lake
              <ArrowRight className="size-4 transition-transform group-hover:translate-x-0.5" />
            </Link>
          </Button>
          <Button asChild size="lg" variant="outline">
            <Link href="#how-it-works">How it works</Link>
          </Button>
        </div>

        <div
          className="mt-10 w-full max-w-5xl animate-page-in [animation-fill-mode:both] motion-reduce:animate-none"
          style={{ animationDelay: "320ms" }}
        >
          <LiveLakes />
        </div>
      </div>
    </section>
  );
}
