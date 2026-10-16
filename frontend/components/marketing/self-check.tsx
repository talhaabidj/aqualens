"use client";

import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { ArrowRight, GitMerge, Satellite, ShieldCheck, TestTube } from "lucide-react";

import { FadeIn } from "@/components/motion/fade-in";
import { Skeleton } from "@/components/ui/skeleton";
import { api } from "@/lib/api-client";
import type { VerifiedReport } from "@/lib/api-types";
import { queryKeys } from "@/lib/query-keys";

const STEPS = [
  {
    icon: Satellite,
    title: "Real scenes, frozen",
    text: "Sentinel-2 scenes on four continents, checksummed, scored by the production code on every change.",
  },
  {
    icon: TestTube,
    title: "Physics and the lab",
    text: "Clear water must be dark in the infrared, land must never read as water, and the chlorophyll signal is checked against NOAA lab samples from western Lake Erie.",
  },
  {
    icon: GitMerge,
    title: "A person approves",
    text: "GitLab Duo agents investigate a failure and propose the fix. Nothing that moves a public score merges without a human sign-off, and past scores are restated in public.",
  },
] as const;

function Figures({ report }: { report: VerifiedReport }) {
  const run = report.earth_truth;
  const checks = [...run.sites.flatMap((s) => s.invariants), ...run.cross_baseline];
  const passed = checks.filter((c) => c.passed).length;
  const lab = report.lab_truth?.overall;
  const items = [
    { value: String(run.summary.sites), label: "real reference scenes" },
    { value: `${passed}/${checks.length}`, label: "physics checks passing" },
    { value: String(run.summary.known_violations.length), label: "known issues, published" },
    lab && lab.spearman_rho !== null
      ? { value: `ρ ${lab.spearman_rho.toFixed(2)}`, label: `vs ${lab.n} NOAA lab samples` }
      : null,
  ].filter((x): x is { value: string; label: string } => x !== null);
  return (
    <dl className="grid grid-cols-2 gap-px overflow-hidden rounded-xl border border-border bg-border sm:grid-cols-4">
      {items.map((it) => (
        <div key={it.label} className="bg-card p-4 sm:p-5">
          <dd className="font-display text-2xl tracking-tight tabular-nums sm:text-3xl">
            {it.value}
          </dd>
          <dt className="mt-1 text-xs text-muted-foreground">{it.label}</dt>
        </div>
      ))}
    </dl>
  );
}

/** The running service's own Earth Truth result, live, with how the checks work. */
export function SelfCheck() {
  const report = useQuery({
    queryKey: queryKeys.verified,
    queryFn: api.getVerified,
    staleTime: 5 * 60 * 1000,
  });
  const run = report.data?.earth_truth;
  return (
    <section aria-labelledby="self-check-heading" className="border-t border-border">
      <div className="container py-16 sm:py-24">
        <FadeIn>
          <p className="inline-flex items-center gap-2 font-mono text-2xs tracking-wider text-muted-foreground uppercase">
            <ShieldCheck className="size-3.5 text-aqua-500" aria-hidden />
            Science that checks itself
          </p>
          <h2
            id="self-check-heading"
            className="mt-2 max-w-3xl font-display text-3xl tracking-tight text-balance sm:text-4xl"
          >
            Unit tests stayed green while the satellite data changed under them.
          </h2>
          <p className="mt-4 max-w-2xl text-muted-foreground">
            In January 2022 ESA changed how Sentinel-2 stores reflectance. Code that missed it reads
            calm water as bright, and synthetic tests never notice. So the running service re-scores
            real scenes with its own code and publishes the result, including what is still wrong.
          </p>
        </FadeIn>

        <FadeIn className="mt-8">
          {report.isPending ? (
            <Skeleton className="h-28 w-full rounded-xl" />
          ) : report.data ? (
            <>
              <Figures report={report.data} />
              <p className="mt-3 font-mono text-2xs text-muted-foreground">
                Live from this service · checked {new Date(run!.checked_at).toLocaleString()}
                {run!.status === "known"
                  ? " · known issues are tracked until a reviewed fix lands"
                  : ""}
              </p>
            </>
          ) : (
            <p className="rounded-xl border border-border bg-card p-5 text-sm text-muted-foreground">
              The live check did not answer just now. The full result is on the verified page.
            </p>
          )}
        </FadeIn>

        <div className="mt-8 grid grid-cols-1 gap-3 md:grid-cols-3">
          {STEPS.map(({ icon: Icon, title, text }, i) => (
            <FadeIn key={title} delay={i * 0.05}>
              <article className="h-full rounded-xl border border-border bg-card p-5">
                <Icon className="size-4 text-aqua-500" aria-hidden />
                <h3 className="mt-3 font-medium">{title}</h3>
                <p className="mt-1 text-sm text-muted-foreground">{text}</p>
              </article>
            </FadeIn>
          ))}
        </div>

        <FadeIn className="mt-6">
          <Link
            href="/verified"
            className="group inline-flex items-center gap-1.5 text-sm font-medium text-aqua-600 hover:text-aqua-500 dark:text-aqua-300"
          >
            See every scene, check and restatement
            <ArrowRight className="size-4 transition-transform group-hover:translate-x-0.5" />
          </Link>
        </FadeIn>
      </div>
    </section>
  );
}
