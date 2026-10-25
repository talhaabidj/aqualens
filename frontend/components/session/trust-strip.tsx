"use client";

import { useQuery } from "@tanstack/react-query";
import { AlertTriangle, ArrowUpRight, CheckCircle2, CircleDashed } from "lucide-react";
import Link from "next/link";

import { api } from "@/lib/api-client";
import type { LiveReport, VerifiedReport } from "@/lib/api-types";
import { queryKeys } from "@/lib/query-keys";
import { cn } from "@/lib/utils";

export type TrustTone = "ok" | "warn" | "muted";

export type TrustItem = {
  /** What is being vouched for, e.g. "Science 1.1.0". */
  label: string;
  /** The fact, in a few words. */
  value: string;
  tone: TrustTone;
};

/** "today", "yesterday" or "on 23 Oct", from an ISO time, against `now` (UTC days). */
export function checkedWhen(at: string | null | undefined, now: Date = new Date()): string {
  if (!at) return "not yet";
  const d = new Date(at);
  if (Number.isNaN(d.getTime())) return "not yet";
  const day = (x: Date) => Math.floor(x.getTime() / 86_400_000);
  const diff = day(now) - day(d);
  if (diff <= 0) return "today";
  if (diff === 1) return "yesterday";
  return `on ${d.toLocaleDateString("en-GB", { day: "numeric", month: "short", timeZone: "UTC" })}`;
}

/**
 * The three facts a reader needs to trust a result, each from a record the service keeps about
 * itself: the science version and its Earth Truth run on real scenes (`/verified`), the data
 * provider contract and the AI models (`/verified/live`). A report that has not loaded gives no
 * item; a report that loaded gives one per fact, so the strip never states more than it has.
 */
export function trustItems(
  verified: VerifiedReport | undefined,
  live: LiveReport | undefined,
  scienceVersion: string | null | undefined,
  now: Date = new Date(),
): TrustItem[] {
  const items: TrustItem[] = [];
  if (verified) {
    const et = verified.earth_truth;
    // The checks ran on the build that serves this page, so the label names its science version.
    // A result made with an older version says so: the pass claim is not about that one.
    const current = verified.build.science_version;
    const note =
      scienceVersion && scienceVersion !== current
        ? ` (this result was made with ${scienceVersion})`
        : "";
    const scenes = et.summary.sites;
    const failures = et.summary.invariant_failures;
    const when = checkedWhen(et.checked_at, now);
    const label = `Science ${current}`;
    if (failures === 0 && et.summary.passed) {
      items.push({
        label,
        value: `every physics check passes on ${scenes} real scenes, checked ${when}${note}`,
        tone: "ok",
      });
    } else if (failures > 0) {
      items.push({
        label,
        value: `${failures} physics ${failures === 1 ? "check fails" : "checks fail"} on the ${scenes} real reference scenes, checked ${when}${note}`,
        tone: "warn",
      });
    } else {
      // Every physics check holds, yet the run did not pass: new violations or regressions
      // against the approved values on the reference scenes.
      items.push({
        label,
        value: `physics checks did not pass: new violations or regressions on the ${scenes} reference scenes, checked ${when}${note}`,
        tone: "warn",
      });
    }
  }
  if (live) {
    const provider = live.upstream?.provider ?? null;
    if (!live.upstream || !provider || !provider.checked) {
      items.push({ label: "Data provider", value: "not checked yet", tone: "muted" });
    } else if (provider.healthy) {
      items.push({
        label: "Data provider",
        value: `delivers what the science assumes, checked ${checkedWhen(live.upstream.checked_at, now)}`,
        tone: "ok",
      });
    } else if (provider.affects_aqualens) {
      items.push({
        label: "Data provider",
        value: "changed in a way that affects results; a person is deciding what to do",
        tone: "warn",
      });
    } else {
      items.push({
        label: "Data provider",
        value: "a change was found; results are not affected",
        tone: "ok",
      });
    }
    const models = live.models;
    if (models.status === "ok") {
      items.push({ label: "AI explanation", value: "models available", tone: "ok" });
    } else if (models.status === "not checked") {
      items.push({ label: "AI explanation", value: "models not checked", tone: "muted" });
    } else {
      items.push({
        label: "AI explanation",
        value: "a model is unavailable; the standard explanation is used",
        tone: "warn",
      });
    }
  }
  return items;
}

const ICON: Record<TrustTone, typeof CheckCircle2> = {
  ok: CheckCircle2,
  warn: AlertTriangle,
  muted: CircleDashed,
};

const ICON_TONE: Record<TrustTone, string> = {
  ok: "text-risk-low-fg dark:text-risk-low",
  warn: "text-risk-medium-fg dark:text-risk-medium",
  muted: "text-muted-foreground",
};

/** The strip from loaded reports; the page's component fetches them. */
export function TrustStripView({
  items,
  loading,
  className,
}: {
  items: TrustItem[];
  loading: boolean;
  className?: string;
}) {
  return (
    <section
      aria-label="How this result is checked"
      className={cn(
        "flex min-h-14 flex-wrap items-center gap-x-6 gap-y-2 rounded-lg border border-border bg-surface-1 px-4 py-3 text-sm",
        className,
      )}
    >
      {loading && items.length === 0 ? (
        <span className="text-muted-foreground" role="status" aria-busy="true">
          Loading the checks behind this result
        </span>
      ) : items.length === 0 ? (
        <span className="text-muted-foreground">
          The checks behind this result could not be loaded right now.
        </span>
      ) : (
        <ul className="contents">
          {items.map((item) => {
            const Icon = ICON[item.tone];
            return (
              <li key={item.label} className="inline-flex items-start gap-1.5">
                <Icon className={cn("mt-0.5 size-4 shrink-0", ICON_TONE[item.tone])} aria-hidden />
                <span>
                  <span className="font-medium">{item.label}</span>
                  <span className="text-muted-foreground">: {item.value}</span>
                </span>
              </li>
            );
          })}
        </ul>
      )}
      <Link
        href="/verified"
        className="ml-auto inline-flex items-center gap-1 text-primary underline-offset-4 hover:underline"
      >
        See the evidence <ArrowUpRight className="size-3.5" aria-hidden />
      </Link>
    </section>
  );
}

/**
 * The trust strip on an assessment: what the running service knows about its own science, its
 * data provider and its AI models, each from `/verified` and `/verified/live` (both cached for
 * five minutes by the API and the page). The strip keeps its height while loading so the page
 * does not move.
 */
export function TrustStrip({
  scienceVersion,
  className,
}: {
  scienceVersion: string | null | undefined;
  className?: string;
}) {
  const verified = useQuery({
    queryKey: queryKeys.verified,
    queryFn: api.getVerified,
    staleTime: 5 * 60 * 1000,
    retry: 1,
  });
  const live = useQuery({
    queryKey: queryKeys.live,
    queryFn: api.getLive,
    staleTime: 5 * 60 * 1000,
    retry: 1,
  });
  const items = trustItems(verified.data, live.data, scienceVersion);
  return (
    <TrustStripView
      items={items}
      loading={verified.isPending || live.isPending}
      className={className}
    />
  );
}
