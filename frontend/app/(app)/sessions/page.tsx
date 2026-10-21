"use client";

import { Plus, Search } from "lucide-react";
import Link from "next/link";
import { Suspense, useEffect, useMemo } from "react";
import { useQueryState } from "nuqs";

import { LoadProblem } from "@/components/app/load-problem";
import { PageHeader } from "@/components/app/page-header";
import { GlyphHistory } from "@/components/art/glyphs";
import { ArtNoAssessments, ArtNoWater } from "@/components/art/illustrations";
import { Button } from "@/components/ui/button";
import { EmptyState } from "@/components/ui/empty-state";
import { Input } from "@/components/ui/input";
import { FilterGroup } from "@/components/session/filter-group";
import { SessionCard } from "@/components/session/session-card";
import { Skeleton } from "@/components/ui/skeleton";
import { FadeIn } from "@/components/motion/fade-in";
import { useSessionPages } from "@/hooks/use-sessions";
import type { RiskLevel, SessionStatus } from "@/lib/api-types";
import { TermInfo } from "@/components/ui/term-info";

const STATUS_FILTERS: { value: SessionStatus | "all"; label: string }[] = [
  { value: "all", label: "All" },
  { value: "processing", label: "Running" },
  { value: "complete", label: "Done" },
  { value: "failed", label: "Stopped" },
];
const RISK_FILTERS: { value: RiskLevel | "all"; label: string }[] = [
  { value: "all", label: "Any" },
  { value: "high", label: "High" },
  { value: "medium", label: "Medium" },
  { value: "low", label: "Low" },
];

export default function SessionsPage() {
  return (
    <Suspense fallback={<SessionsPageSkeleton />}>
      <SessionsPageContent />
    </Suspense>
  );
}

function SessionsPageContent() {
  const [status, setStatus] = useQueryState("status", { defaultValue: "all" });
  const [risk, setRisk] = useQueryState("risk", { defaultValue: "all" });
  const [query, setQuery] = useQueryState("q", { defaultValue: "" });
  const sessions = useSessionPages(100);
  const loaded = useMemo(() => sessions.data?.pages.flatMap((p) => p.items) ?? [], [sessions.data]);
  // The API's count of every assessment, not only the pages loaded so far.
  const total = sessions.data?.pages.at(-1)?.total ?? 0;

  const needle = query.trim().toLowerCase();
  const filtering = status !== "all" || risk !== "all" || Boolean(needle);
  // A filter or search covers every assessment: the remaining pages load while one is active.
  const { hasNextPage, isFetchingNextPage, isFetchNextPageError, fetchNextPage } = sessions;
  // A page that failed stops the automatic loading (no retry loop against a struggling API);
  // the person can try again.
  const stalled = Boolean(hasNextPage && isFetchNextPageError);
  useEffect(() => {
    if (filtering && hasNextPage && !isFetchingNextPage && !stalled) void fetchNextPage();
  }, [filtering, hasNextPage, isFetchingNextPage, stalled, fetchNextPage]);

  const filtered = loaded.filter((s) => {
    const statusOk = status === "all" || s.status === status;
    const riskOk = risk === "all" || s.risk_level === risk;
    const nameOk = !needle || s.water_body_name.toLowerCase().includes(needle);
    return statusOk && riskOk && nameOk;
  });

  return (
    <div className="container max-w-5xl py-8 sm:py-10">
      <FadeIn>
        <PageHeader
          glyph={GlyphHistory}
          title="Assessments"
          lead="Every satellite look on this service, newest first."
          actions={
            <Button asChild>
              <Link href="/monitor">
                <Plus className="size-4" aria-hidden /> New assessment
              </Link>
            </Button>
          }
        />
      </FadeIn>

      {total > 0 || sessions.isLoading ? (
        <div className="mt-6 flex flex-wrap items-center gap-3">
          <label className="relative min-w-56 flex-1">
            <span className="sr-only">Search by water body</span>
            <Search
              className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-muted-foreground"
              aria-hidden
            />
            <Input
              value={query}
              onChange={(e) => setQuery(e.target.value || null)}
              placeholder="Search by water body"
              className="pl-9"
            />
          </label>
          <FilterGroup
            label="Level"
            info={<TermInfo termKey="riskLevels" side="bottom" />}
            value={risk}
            options={RISK_FILTERS}
            onChange={(v) => setRisk(v)}
          />
          <FilterGroup
            label="Status"
            value={status}
            options={STATUS_FILTERS}
            onChange={(v) => setStatus(v)}
          />
        </div>
      ) : null}

      <section className="mt-6">
        {sessions.error && !sessions.data ? (
          <LoadProblem error={sessions.error} what="list" onRetry={() => sessions.refetch()} />
        ) : sessions.isLoading ? (
          <div className="space-y-2">
            {Array.from({ length: 6 }).map((_, i) => (
              <Skeleton key={i} className="h-20 w-full rounded-lg" />
            ))}
          </div>
        ) : total === 0 ? (
          <EmptyState
            art={<ArtNoAssessments className="w-48" />}
            title="No assessments yet"
            body="Pick a lake or reservoir and AquaLens reads the newest satellite image that sees it. It takes about a minute."
            action={
              <Button asChild>
                <Link href="/monitor">Assess a water body</Link>
              </Button>
            }
          />
        ) : filtered.length === 0 && !(filtering && hasNextPage) ? (
          <EmptyState
            art={<ArtNoWater className="w-40" />}
            title="Nothing matches"
            body="No assessment fits that search and those filters."
            action={
              <Button
                variant="outline"
                onClick={() => {
                  setQuery(null);
                  setRisk(null);
                  setStatus(null);
                }}
              >
                Clear the filters
              </Button>
            }
          />
        ) : (
          <>
            <p className="mb-2 text-sm text-muted-foreground" aria-live="polite">
              {filtering
                ? stalled
                  ? `${filtered.length} found in the newest ${loaded.length} of ${total}; the rest could not be loaded.`
                  : hasNextPage
                    ? `${filtered.length} found so far, searching all ${total}…`
                    : `${filtered.length} of ${total}`
                : loaded.length < total
                  ? `Newest ${loaded.length} of ${total} assessments`
                  : `${total} assessments`}
            </p>
            <ul className="divide-y divide-border rounded-xl border border-border bg-card p-1.5">
              {filtered.map((s) => (
                <li key={s.id}>
                  <SessionCard session={s} />
                </li>
              ))}
            </ul>
            {hasNextPage && (!filtering || stalled) ? (
              <div className="mt-4 flex justify-center">
                <Button
                  variant="outline"
                  onClick={() => void fetchNextPage()}
                  disabled={isFetchingNextPage}
                >
                  {isFetchingNextPage ? "Loading…" : stalled ? "Try again" : "Show more"}
                </Button>
              </div>
            ) : null}
          </>
        )}
      </section>
    </div>
  );
}

function SessionsPageSkeleton() {
  return (
    <div className="container max-w-5xl py-10">
      <h1 className="text-3xl font-semibold tracking-tight sm:text-4xl">Assessments</h1>
      <div className="space-y-2 mt-6">
        {Array.from({ length: 6 }).map((_, i) => (
          <Skeleton key={i} className="h-20 w-full rounded-lg" />
        ))}
      </div>
    </div>
  );
}
