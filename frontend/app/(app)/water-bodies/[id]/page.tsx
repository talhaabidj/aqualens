"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { ArrowLeft, ArrowRight, ChevronRight, Download } from "lucide-react";

import { LoadProblem } from "@/components/app/load-problem";
import { LazyMiniMap } from "@/components/map/lazy-mini-map";
import { FadeIn } from "@/components/motion/fade-in";
import { ScenePicture } from "@/components/session/scene-picture";
import { SectionCard } from "@/components/app/section-card";
import { GlyphGauge, GlyphHistory, GlyphWaterMap } from "@/components/art/glyphs";
import { Disclosure } from "@/components/ui/disclosure";
import { AssessAgainButton } from "@/components/water-body/assess-again-button";
import { DrinkingWaterBadge } from "@/components/water-body/drinking-water-badge";
import { DrinkingWaterToggle } from "@/components/water-body/drinking-water-toggle";
import {
  restatedText,
  jumpsAcrossLevels,
  looksFrom,
  RiskHistoryChart,
  VariableReadingsNote,
} from "@/components/water-body/risk-history-chart";
import { ForecastNote } from "@/components/water-body/forecast-note";
import { LabSamplesCard } from "@/components/water-body/lab-samples-card";
import { SatelliteTrendCard } from "@/components/water-body/satellite-trend";
import { EmailWatch } from "@/components/water-body/email-watch";
import { WatchButton } from "@/components/water-body/watch-button";
import { WaterBodyActions } from "@/components/water-body/water-body-actions";
import { api, openOwnedFile } from "@/lib/api-client";
import type { RiskLevel } from "@/lib/api-types";
import { formatArea, formatDate, formatRelative } from "@/lib/format";
import { pointToLatLng, waterBodyTitle } from "@/lib/location";
import { formatLatLng } from "@/lib/point";
import { queryKeys } from "@/lib/query-keys";
import { cn } from "@/lib/utils";

const LEVEL_TEXT: Record<RiskLevel, string> = {
  low: "text-risk-low-fg dark:text-risk-low",
  medium: "text-risk-medium-fg dark:text-risk-medium",
  high: "text-risk-high-fg dark:text-risk-high",
};
const LEVEL_WORD: Record<RiskLevel, string> = { low: "Low", medium: "Medium", high: "High" };

export default function WaterBodyDetail() {
  const params = useParams<{ id: string }>();
  const id = params.id;

  const waterBody = useQuery({
    queryKey: queryKeys.waterBody(id),
    queryFn: () => api.getWaterBody(id),
  });
  const sessions = useQuery({
    queryKey: queryKeys.sessions({ water_body_id: id }),
    queryFn: () => api.listAllSessions({ water_body_id: id }),
  });

  if (!waterBody.data && waterBody.error) {
    return (
      <div className="container max-w-6xl py-16">
        <LoadProblem
          error={waterBody.error}
          what="water body"
          back={{ href: "/water-bodies", label: "All water bodies" }}
          onRetry={() => waterBody.refetch()}
        />
      </div>
    );
  }

  if (!waterBody.data) {
    return (
      <div
        className="container max-w-6xl py-10"
        aria-busy="true"
        aria-label="Loading the water body"
      >
        <div className="h-10 w-72 animate-shimmer rounded-md shimmer" />
        <div className="mt-8 aspect-[3/1] animate-shimmer rounded-2xl shimmer" />
      </div>
    );
  }

  const wb = waterBody.data;
  const centroid = pointToLatLng(wb.centroid);
  const title = waterBodyTitle({ name: wb.name, lat: centroid?.lat, lng: centroid?.lng });
  const looks = looksFrom(sessions.data ?? []);
  // The newest completed assessment (the list is newest first): its picture, level and score
  // together, so they always describe the same look.
  const latestSession = (sessions.data ?? []).find((s) => s.status === "complete");
  // The oldest satellite image any assessment of this water read.
  const firstImage = (sessions.data ?? [])
    .map((s) => s.scene_capture_date)
    .filter((d): d is string => Boolean(d))
    .sort()[0];
  const latestLevel =
    latestSession && latestSession.confidence !== "insufficient" ? latestSession.risk_level : null;
  const latestScore =
    latestLevel && latestSession?.risk_score != null
      ? Math.round(latestSession.risk_score * 100)
      : null;
  const running = (sessions.data ?? []).filter(
    (s) => s.status === "processing" || s.status === "pending",
  );

  return (
    <div className="container max-w-6xl py-8 sm:py-10">
      <FadeIn>
        <Link
          href="/water-bodies"
          className="inline-flex items-center gap-1 eyebrow transition-colors hover:text-foreground"
        >
          <ArrowLeft className="size-3.5" aria-hidden /> Water bodies
        </Link>
        <div className="mt-2 flex flex-wrap items-end justify-between gap-x-6 gap-y-4">
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
              <h1 className="text-3xl font-semibold tracking-tight sm:text-4xl">{title}</h1>
              {wb.drinking_water_source ? <DrinkingWaterBadge /> : null}
            </div>
            <p className="mt-1 text-sm text-muted-foreground">
              {/* Added is when the record was made; assessments can read images from before it. */}
              {formatArea(wb.area_km2)} · added {formatDate(wb.created_at)}
              {firstImage ? ` · images since ${formatDate(firstImage)}` : null}
              {centroid ? (
                <span className="font-mono text-xs">
                  {" "}
                  · {formatLatLng(centroid.lng, centroid.lat, 3)}
                </span>
              ) : null}
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <WatchButton waterBodyId={wb.id} />
            <EmailWatch waterBodyId={wb.id} />
            <DrinkingWaterToggle waterBody={wb} />
            <AssessAgainButton waterBodyId={wb.id} label="Assess now" />
            <WaterBodyActions waterBody={wb} />
          </div>
        </div>
      </FadeIn>

      {sessions.isLoading ? (
        // The header's place is kept while the assessments load, so nothing below jumps.
        <div className="mt-8 grid grid-cols-1 overflow-hidden rounded-2xl border border-border md:grid-cols-[1.4fr_1fr]">
          <div className="aspect-[3/2] animate-shimmer shimmer" />
          <div className="space-y-3 p-8">
            <div className="h-4 w-32 animate-shimmer rounded shimmer" />
            <div className="h-10 w-48 animate-shimmer rounded-md shimmer" />
          </div>
        </div>
      ) : latestSession ? (
        <FadeIn>
          <Link
            href={`/sessions/${latestSession.id}`}
            className="group mt-8 grid grid-cols-1 overflow-hidden rounded-2xl border border-border bg-card shadow-elev-2 transition-shadow hover:shadow-elev-3 md:grid-cols-[1.4fr_1fr]"
          >
            <ScenePicture
              image={latestSession.scene_image}
              geometry={wb.geometry as never}
              level={latestLevel}
              alt={`Latest satellite image of ${title}`}
              priority
              className="rounded-none"
            />
            <div className="flex flex-col justify-center gap-3 p-6 sm:p-8">
              <p className="eyebrow">Latest assessment</p>
              {latestLevel ? (
                <p className={cn("text-4xl font-semibold tracking-tight", LEVEL_TEXT[latestLevel])}>
                  {LEVEL_WORD[latestLevel]}
                  <span className="ml-3 text-2xl text-foreground tabular-nums">{latestScore}</span>
                  <span className="text-base font-normal text-muted-foreground"> / 100</span>
                </p>
              ) : (
                <p className="text-2xl font-semibold tracking-tight">No clear view</p>
              )}
              <p className="text-sm text-muted-foreground">
                {latestSession.scene_capture_date
                  ? `Satellite image of ${formatDate(latestSession.scene_capture_date)}, ${formatRelative(latestSession.scene_capture_date)}.`
                  : null}
              </p>
              <ForecastNote id={id} />
              <span className="inline-flex items-center gap-1 text-sm font-medium text-primary">
                Open the assessment
                <ArrowRight
                  className="size-4 transition-transform group-hover:translate-x-0.5"
                  aria-hidden
                />
              </span>
            </div>
          </Link>
        </FadeIn>
      ) : null}

      <div className="mt-8">
        <section className="space-y-6 min-w-0">
          <FadeIn>
            <SectionCard
              glyph={GlyphGauge}
              title="Risk over time"
              lead="One dot per satellite image, coloured by its risk level."
            >
              {sessions.isLoading ? (
                <div className="h-64 animate-shimmer rounded-md shimmer" />
              ) : (
                <>
                  <RiskHistoryChart looks={looks} />
                  {jumpsAcrossLevels(looks) ? <VariableReadingsNote /> : null}
                </>
              )}
            </SectionCard>
          </FadeIn>

          <FadeIn>
            <SatelliteTrendCard waterBodyId={wb.id} />
          </FadeIn>
          <FadeIn>
            <LabSamplesCard waterBodyId={wb.id} />
          </FadeIn>

          <FadeIn>
            <SectionCard
              glyph={GlyphHistory}
              title="Every assessment"
              lead="Newest first; open one for its full result."
              action={
                looks.length > 0 ? (
                  <a
                    href={api.assessmentsCsvUrl(wb.id)}
                    className="inline-flex items-center gap-1 text-sm font-medium text-primary underline-offset-4 hover:underline"
                    onClick={(event) => {
                      event.preventDefault();
                      void openOwnedFile(api.assessmentsCsvUrl(wb.id));
                    }}
                  >
                    <Download className="size-3.5" aria-hidden /> CSV
                  </a>
                ) : null
              }
            >
              {running.length > 0 ? (
                <p className="mb-3 rounded-md border border-aqua-500/30 bg-aqua-500/5 px-3 py-2 text-sm">
                  {running.length === 1 ? "An assessment is" : `${running.length} assessments are`}{" "}
                  running.{" "}
                  <Link href={`/sessions/${running[0]!.id}`} className="underline">
                    Follow it
                  </Link>
                </p>
              ) : null}
              {looks.length > 0 ? (
                <ul className="divide-y divide-border">
                  {[...looks].reverse().map((look) => (
                    <li key={look.sceneDate}>
                      <Link
                        href={`/sessions/${look.sessionId}`}
                        className="group grid grid-cols-[minmax(0,1fr)_auto] items-center gap-3 py-3"
                      >
                        <span className="min-w-0">
                          <span className="block text-sm group-hover:underline">
                            Scene of {formatDate(look.sceneDate)}
                          </span>
                          <span className="block text-xs text-muted-foreground">
                            {formatRelative(look.sceneDate)}
                            {restatedText(look) ? ` · ${restatedText(look)}` : ""}
                            {look.assessments > 1
                              ? ` · assessed ${look.assessments} times, ${
                                  look.range[0] === look.range[1]
                                    ? "same score each time"
                                    : `scores ${look.range[0]}–${look.range[1]}, newest shown`
                                }`
                              : ""}
                          </span>
                        </span>
                        <span className="flex items-center gap-3">
                          <span className="text-right">
                            <span
                              className={cn(
                                "block text-xs font-medium capitalize",
                                LEVEL_TEXT[look.level],
                              )}
                            >
                              {look.level}
                            </span>
                            <span className="font-mono text-sm tabular-nums">
                              {look.score}
                              <span className="text-muted-foreground"> / 100</span>
                            </span>
                          </span>
                          <ChevronRight
                            className="size-4 text-muted-foreground transition-transform group-hover:translate-x-0.5"
                            aria-hidden
                          />
                        </span>
                      </Link>
                    </li>
                  ))}
                </ul>
              ) : running.length === 0 ? (
                <p className="text-sm text-muted-foreground">
                  No assessments yet. Use “Assess now” above.
                </p>
              ) : null}
            </SectionCard>
          </FadeIn>
        </section>

        <FadeIn className="mt-6">
          <Disclosure
            // Remounted once the assessments are known, so defaultOpen applies to the answer.
            key={sessions.isLoading ? "loading" : latestSession ? "assessed" : "not-assessed"}
            title="Where it is on the map"
            summary="The outline that every assessment of this water reads."
            // Without an assessment there is no picture of the place above: show the map.
            defaultOpen={!sessions.isLoading && !latestSession}
            icon={<GlyphWaterMap className="size-11" />}
          >
            <LazyMiniMap polygon={wb.geometry} />
          </Disclosure>
        </FadeIn>
      </div>
    </div>
  );
}
