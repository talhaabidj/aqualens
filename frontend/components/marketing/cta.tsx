"use client";

import Link from "next/link";
import { ArrowRight } from "lucide-react";

import { ArtSatelliteReads } from "@/components/art/illustrations";
import { FadeIn } from "@/components/motion/fade-in";
import { Button } from "@/components/ui/button";

export function CTA() {
  return (
    <section className="container py-24 sm:py-32">
      <FadeIn>
        <div className="relative isolate overflow-hidden rounded-2xl border border-border bg-card p-10 shadow-elev-3 sm:p-14">
          <div
            aria-hidden
            className="pointer-events-none absolute -inset-1 -z-10 bg-linear-to-br from-aqua-500/15 via-transparent to-aqua-700/20"
          />
          <ArtSatelliteReads className="pointer-events-none absolute -top-4 -right-6 -z-10 hidden w-56 opacity-80 lg:block" />
          <div className="grid grid-cols-1 items-center gap-8 sm:grid-cols-[2fr_1fr]">
            <div>
              <p className="eyebrow">Ready when you are</p>
              <h2 className="mt-2 max-w-xl text-3xl font-semibold tracking-tight sm:text-4xl">
                Point AquaLens at your reservoir and see what the satellite sees.
              </h2>
              <p className="mt-3 max-w-xl text-balance text-muted-foreground">
                Tap a lake or reservoir on the map. The satellite image, the risk and a
                plain-language explanation arrive in about a minute, with no account required.
              </p>
            </div>
            <div className="flex flex-wrap items-center gap-3 sm:justify-end">
              <Button asChild size="lg">
                <Link href="/monitor" className="group">
                  Assess a water body
                  <ArrowRight className="size-4 transition-transform group-hover:translate-x-0.5" />
                </Link>
              </Button>
              <Button asChild size="lg" variant="outline">
                <Link href="/dashboard">Open the app</Link>
              </Button>
            </div>
          </div>
        </div>
      </FadeIn>
    </section>
  );
}
