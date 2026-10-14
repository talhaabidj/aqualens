"use client";

import Link from "next/link";
import { motion } from "framer-motion";
import { ArrowRight } from "lucide-react";

import { LiveAssessment } from "@/components/marketing/live-assessment";
import { Button } from "@/components/ui/button";

export function Hero() {
  return (
    <section className="relative isolate overflow-hidden">
      <div className="grid-bg absolute inset-0 -z-10 opacity-60" aria-hidden />
      <div
        className="absolute inset-x-0 -top-32 -z-10 mx-auto h-[600px] w-[700px] max-w-full rounded-full bg-aqua-500/20 blur-[120px]"
        aria-hidden
      />

      <div className="container relative flex flex-col items-center pb-16 pt-16 text-center sm:pb-28 sm:pt-32">
        <motion.div
          initial={{ opacity: 0, y: 8 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.5, ease: [0.22, 1, 0.36, 1] }}
          className="mb-6 inline-flex items-center gap-2 rounded-full border border-border bg-card px-3 py-1 text-2xs font-medium uppercase tracking-wider text-muted-foreground shadow-elev-1"
        >
          <span className="size-1.5 animate-pulse rounded-full bg-risk-low" />
          For drinking-water utilities and reservoir managers
        </motion.div>

        <motion.h1
          initial={{ opacity: 0, y: 16 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.7, ease: [0.22, 1, 0.36, 1], delay: 0.08 }}
          className="max-w-4xl text-balance font-display text-[2.6rem] leading-[1.05] tracking-tight sm:text-6xl"
        >
          Know which water to{" "}
          <span className="bg-gradient-to-br from-aqua-300 via-aqua-500 to-aqua-700 bg-clip-text text-transparent">
            sample first
          </span>
          .
        </motion.h1>

        <motion.p
          initial={{ opacity: 0, y: 16 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.7, ease: [0.22, 1, 0.36, 1], delay: 0.16 }}
          className="mt-5 max-w-2xl text-balance text-base text-muted-foreground sm:text-lg"
        >
          AquaLens screens every lake and reservoir you manage from free Sentinel-2 imagery, ranks
          where a lab sample would most likely change the answer, and checks its own science against
          real scenes and lab results every time its code changes.
        </motion.p>

        <motion.div
          initial={{ opacity: 0, y: 16 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.7, ease: [0.22, 1, 0.36, 1], delay: 0.22 }}
          className="mt-8 flex flex-wrap items-center justify-center gap-3"
        >
          <Button asChild size="lg">
            <Link href="/monitor" className="group">
              Assess a water body
              <ArrowRight className="size-4 transition-transform group-hover:translate-x-0.5" />
            </Link>
          </Button>
          <Button asChild size="lg" variant="outline">
            <Link href="/verified">See how it checks itself</Link>
          </Button>
        </motion.div>

        <motion.div
          initial={{ opacity: 0, y: 20 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.8, ease: [0.22, 1, 0.36, 1], delay: 0.32 }}
          className="mt-14 w-full max-w-5xl"
        >
          <LiveAssessment />
        </motion.div>
      </div>
    </section>
  );
}
