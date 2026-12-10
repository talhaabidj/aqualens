"use client";

import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { ArrowRight } from "lucide-react";

import { FadeIn } from "@/components/motion/fade-in";
import { Skeleton } from "@/components/ui/skeleton";
import { api } from "@/lib/api-client";
import type { VerifiedReport } from "@/lib/api-types";
import { formatDateTime } from "@/lib/format";
import { queryKeys } from "@/lib/query-keys";

function Figures({ report }: { report: VerifiedReport }) {
  const run = report.earth_truth;
  const checks = [...run.sites.flatMap((s) => s.invariants), ...run.cross_baseline];
  const passed = checks.filter((c) => c.passed).length;
  const lab = report.lab_truth?.overall;
  // Plain figures: the reference scenes and the lab check. Known issues and the daily lake checks
  // are on /verified with what they cover; a bare count here read as a claim about every lake.
  const items = [
    { value: String(run.summary.sites), label: "real satellite scenes re-scored on every change" },
    { value: `${passed}/${checks.length}`, label: "physics checks pass on them" },
    lab && lab.spearman_rho !== null
      ? {
          value: lab.spearman_rho.toFixed(2),
          label: `agreement with ${lab.n} lab samples (1.00 would be perfect)`,
        }
      : null,
  ].filter((x): x is { value: string; label: string } => x !== null);
  return (
    <dl className="grid grid-cols-1 gap-px overflow-hidden rounded-xl border border-border bg-border sm:grid-cols-3">
      {items.map((it) => (
        <div key={it.label} className="bg-card p-4 sm:p-5">
          <dd className="text-2xl font-semibold tracking-tight tabular-nums sm:text-3xl">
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
      <div className="container py-20 sm:py-28">
        <FadeIn>
          <p className="eyebrow">How the science is checked</p>
          <h2
            id="self-check-heading"
            className="mt-2 max-w-3xl text-3xl font-semibold tracking-tight text-balance sm:text-4xl"
          >
            Science that checks itself.
          </h2>
          <p className="mt-4 max-w-2xl text-muted-foreground">
            On every change, real satellite photos are scored again and compared with lab tests, and
            the result is published here, including what is still wrong.
          </p>
        </FadeIn>

        <FadeIn className="mt-8">
          {report.isPending ? (
            <Skeleton className="h-28 w-full rounded-xl" />
          ) : report.data ? (
            <>
              <Figures report={report.data} />
              <p className="mt-3 text-xs text-muted-foreground">
                Live from this service · checked {formatDateTime(run!.checked_at)}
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
