"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { ArrowLeft, Droplet, FileText, MoreHorizontal, Mountain, Plus, Trash2 } from "lucide-react";

import { LoadProblem } from "@/components/app/load-problem";
import { GlyphGauge, GlyphSpectralBands } from "@/components/art/glyphs";
import { ArtCloudy, ArtError } from "@/components/art/illustrations";
import { EvidenceList } from "@/components/evidence/evidence-list";
import { LazyMiniMap } from "@/components/map/lazy-mini-map";
import { FadeIn } from "@/components/motion/fade-in";
import { DownloadReportButton } from "@/components/report/download-button";
import { ActivityCards } from "@/components/session/activity-cards";
import { AOIBanner } from "@/components/session/aoi-banner";
import { AgentTraceCard } from "@/components/session/agent-trace";
import { AnalysisSummaryCard } from "@/components/session/analysis-summary-card";
import { AssessmentHero } from "@/components/session/assessment-hero";
import { ConfidenceCard } from "@/components/session/confidence-card";
import { DriversCard } from "@/components/session/drivers-card";
import { FootprintCard } from "@/components/session/footprint-card";
import { IndexGrid } from "@/components/session/index-grid";
import { IndexTable } from "@/components/session/index-table";
import { OpenDataCard } from "@/components/session/open-data-card";
import { ProcessingSkeleton } from "@/components/session/processing-skeleton";
import { RiskCard, summaryQuotesLimitations } from "@/components/session/risk-card";
import { SceneMetadata } from "@/components/session/scene-metadata";
import { ShareButton } from "@/components/session/share-button";
import { TrustStrip } from "@/components/session/trust-strip";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Disclosure } from "@/components/ui/disclosure";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { EmailWatch } from "@/components/water-body/email-watch";
import { AssessAgainButton } from "@/components/water-body/assess-again-button";
import { WatchButton } from "@/components/water-body/watch-button";
import { useSession } from "@/hooks/use-sessions";
import { api } from "@/lib/api-client";
import { formatDate } from "@/lib/format";
import { looksLikeCoords, pointToLatLng, waterBodyTitle } from "@/lib/location";
import { formatLatLng } from "@/lib/point";
import { queryKeys } from "@/lib/query-keys";

export default function SessionDetailPage() {
  const params = useParams<{ id: string }>();
  const id = params.id;
  const { data, error, refetch } = useSession(id, { polling: true });

  // A failed load is checked first: with no data, the loading branch below would show a skeleton
  // for ever. Data already on screen stays when a later poll fails.
  if (!data && error) {
    return (
      <div className="container max-w-6xl py-16">
        <LoadProblem
          error={error}
          what="assessment"
          back={{ href: "/sessions", label: "All assessments" }}
          onRetry={() => refetch()}
        />
      </div>
    );
  }

  if (!data) {
    return <AssessmentLoading />;
  }

  const stillRunning = data.status === "processing" || data.status === "pending";
  const isFailed = data.status === "failed";
  const hasIndices = data.indices.length > 0;
  // Only an outline's water, away from the shore, is scored: whatever its land share, a look with
  // enough clear water gets a verdict and the agents. "Not water" means too little to measure.
  const aoiHasWater = data.citizen_summary?.tone !== "not_water";
  const centroid = pointToLatLng(data.water_body.centroid);
  const title = waterBodyTitle({
    name: data.water_body.name,
    lat: centroid?.lat ?? null,
    lng: centroid?.lng ?? null,
  });
  const insufficient = data.quality?.level === "insufficient";
  const showActivities = Boolean(data.citizen_summary) && aoiHasWater && !insufficient;
  // Older assessments have no per-use verdicts and show the full summary card instead.
  const summaryCardShown = showActivities && !data.citizen_summary?.activities?.length;

  return (
    <div className="container max-w-6xl py-8 sm:py-10">
      <FadeIn>
        <header className="flex flex-wrap items-end justify-between gap-4">
          <div className="min-w-0">
            <Link
              href="/sessions"
              className="inline-flex items-center gap-1 eyebrow transition-colors hover:text-foreground"
            >
              <ArrowLeft className="size-3.5" aria-hidden /> Assessments
            </Link>
            <h1 className="mt-2 text-3xl font-semibold tracking-tight text-balance sm:text-4xl">
              {title}
            </h1>
            <p className="mt-1 text-sm text-muted-foreground">
              Satellite images from {formatDate(data.start_date)} to {formatDate(data.end_date)}
              {/* An unnamed water body is already titled by its coordinates. */}
              {centroid && !looksLikeCoords(title) ? (
                <span className="font-mono text-xs">
                  {" "}
                  · {formatLatLng(centroid.lng, centroid.lat, 3)}
                </span>
              ) : null}
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <WatchButton waterBodyId={data.water_body.id} />
            <EmailWatch waterBodyId={data.water_body.id} />
            {data.status === "failed" || stillRunning ? null : (
              // a stopped run offers the same action in its notice; a running one has nothing to redo
              <AssessAgainButton waterBodyId={data.water_body.id} variant="outline" size="sm" />
            )}
            {stillRunning ? null : (
              <ShareButton
                title={`${title} · AquaLens`}
                text={data.citizen_summary?.headline ?? `Water assessment of ${title}`}
              />
            )}
            {data.report_id ? (
              <DownloadReportButton sessionId={data.id} className="h-9 px-3 text-sm" />
            ) : null}
            <DropdownMenu>
              <DropdownMenuTrigger asChild>
                <Button variant="outline" size="icon" aria-label="More actions">
                  <MoreHorizontal className="size-4" aria-hidden />
                </Button>
              </DropdownMenuTrigger>
              <DropdownMenuContent align="end" className="w-56">
                <DropdownMenuItem asChild>
                  <Link href={`/sessions/${data.id}/evidence`}>
                    <Plus className="size-4" aria-hidden /> Add a field observation
                  </Link>
                </DropdownMenuItem>
                <DropdownMenuItem asChild>
                  <Link href={`/sessions/${data.id}/report`}>
                    <FileText className="size-4" aria-hidden /> Open the printable report
                  </Link>
                </DropdownMenuItem>
                <DropdownMenuItem asChild>
                  <Link href={`/water-bodies/${data.water_body.id}`}>
                    <Droplet className="size-4" aria-hidden /> All assessments of this water
                  </Link>
                </DropdownMenuItem>
              </DropdownMenuContent>
            </DropdownMenu>
          </div>
        </header>
      </FadeIn>

      <div className="space-y-8 mt-8">
        {stillRunning ? (
          <ProcessingSkeleton
            status={data.status}
            message={data.status_message}
            sessionId={data.id}
            waterFraction={data.water_fraction}
            unscored={data.quality?.level === "insufficient"}
          />
        ) : (
          <>
            {isFailed ? (
              <FadeIn>
                <FailureNotice
                  sessionId={data.id}
                  waterBodyId={data.water_body.id}
                  message={data.status_message}
                />
              </FadeIn>
            ) : null}
            {/* A land outline's summary already says it is land ("not water"); say it once. */}
            {data.aoi_type &&
            data.aoi_type !== "water" &&
            !(data.aoi_type === "land" && data.citizen_summary?.tone === "not_water") ? (
              <FadeIn>
                <AOIBanner aoiType={data.aoi_type} waterFraction={data.water_fraction} />
              </FadeIn>
            ) : null}
            {!isFailed ? (
              <FadeIn>
                <AssessmentHero session={data} />
              </FadeIn>
            ) : null}
            {showActivities && data.citizen_summary ? (
              <FadeIn>
                {data.citizen_summary.activities?.length ? (
                  <ActivityCards summary={data.citizen_summary} />
                ) : (
                  // Older assessments have no per-use verdicts: their guidance for people, pets
                  // and children is in the full summary.
                  <AnalysisSummaryCard summary={data.citizen_summary} />
                )}
              </FadeIn>
            ) : null}
            {!isFailed && (data.quality || (aoiHasWater && data.scene_id)) ? (
              <div className="grid grid-cols-1 gap-6 lg:grid-cols-[3fr_2fr]">
                {aoiHasWater && data.scene_id ? (
                  <FadeIn>
                    <DriversCard sessionId={data.id} />
                  </FadeIn>
                ) : null}
                {data.quality ? (
                  <FadeIn>
                    <ConfidenceCard quality={data.quality} bloom={data.bloom ?? null} />
                  </FadeIn>
                ) : null}
              </div>
            ) : null}
            {data.evidence.length ? (
              <FadeIn>
                <EvidenceList sessionId={data.id} items={data.evidence} />
              </FadeIn>
            ) : null}
            {data.risk && !insufficient ? (
              <FadeIn>
                <Disclosure
                  title="How the score was worked out"
                  summary="What pushed the score up or down, how to read it, and its limits."
                  icon={<GlyphGauge className="size-10" />}
                >
                  <RiskCard
                    risk={data.risk}
                    hideLimitations={
                      summaryCardShown && summaryQuotesLimitations(data.risk, data.citizen_summary)
                    }
                  />
                  {data.citizen_summary?.citations.length ? (
                    <div className="mt-6">
                      <p className="eyebrow">Sources the explanation cites</p>
                      <ul className="space-y-1.5 mt-2 text-sm">
                        {data.citizen_summary.citations.slice(0, 6).map((c) => (
                          <li key={c.uri}>
                            <a
                              href={c.uri}
                              target="_blank"
                              rel="noreferrer noopener"
                              className="text-primary underline-offset-4 hover:underline"
                            >
                              {c.title?.trim() || c.uri}
                            </a>
                            {c.published_at ? (
                              <span className="text-muted-foreground"> · {c.published_at}</span>
                            ) : null}
                          </li>
                        ))}
                      </ul>
                    </div>
                  ) : null}
                </Disclosure>
              </FadeIn>
            ) : null}
            {data.status === "complete" && !insufficient ? (
              <FadeIn>
                <TrustStrip scienceVersion={data.risk?.science_version ?? null} />
              </FadeIn>
            ) : null}
            <FadeIn>
              <Disclosure
                title="Technical details"
                summary="Spectral indices, the satellite scene, the agents' steps, the footprint and open data."
                icon={<GlyphSpectralBands className="size-10" />}
              >
                <div className="space-y-8">
                  {hasIndices ? (
                    <>
                      <IndexGrid indices={data.indices} />
                      <IndexTable indices={data.indices} />
                    </>
                  ) : (
                    <p className="text-sm text-muted-foreground">
                      No spectral indices were stored for this assessment.
                    </p>
                  )}
                  <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
                    <SceneMetadata session={data} />
                    <div className="space-y-2">
                      <p className="eyebrow">Outline on the map</p>
                      <LazyMiniMap polygon={data.water_body.geometry} />
                    </div>
                  </div>
                  {aoiHasWater ? (
                    <AgentTraceCard
                      sessionId={data.id}
                      sessionStatus={data.status}
                      modelId={data.risk?.model_id}
                    />
                  ) : (
                    <NoAgentLayerNotice />
                  )}
                  <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
                    {data.footprint ? (
                      <FootprintCard
                        footprint={data.footprint}
                        reusedFrom={data.risk?.explanation_from ?? null}
                      />
                    ) : null}
                    {data.status === "complete" ? (
                      <OpenDataCard sessionId={data.id} waterBodyId={data.water_body.id} />
                    ) : null}
                  </div>
                  <dl className="grid grid-cols-1 gap-x-6 gap-y-2 text-sm sm:grid-cols-2">
                    <div className="flex justify-between gap-3 border-b border-border/60 pb-2">
                      <dt className="text-muted-foreground">Assessment ID</dt>
                      <dd className="font-mono text-xs">{data.id}</dd>
                    </div>
                    {data.risk ? (
                      <div className="flex justify-between gap-3 border-b border-border/60 pb-2">
                        <dt className="text-muted-foreground">Narrative written by</dt>
                        <dd className="font-mono text-xs">{data.risk.model_id}</dd>
                      </div>
                    ) : null}
                  </dl>
                </div>
              </Disclosure>
            </FadeIn>
          </>
        )}
      </div>
    </div>
  );
}

/** The page's shape while it loads (not the pipeline steps: nothing is being computed). */
function AssessmentLoading() {
  return (
    <div
      className="container max-w-6xl py-8 sm:py-10"
      aria-busy="true"
      aria-label="Loading the assessment"
    >
      <div className="h-4 w-28 animate-shimmer rounded shimmer" />
      <div className="mt-3 h-10 w-80 max-w-full animate-shimmer rounded-md shimmer" />
      <div className="mt-2 h-4 w-64 animate-shimmer rounded shimmer" />
      <div className="mt-8 grid grid-cols-1 overflow-hidden rounded-2xl border border-border lg:grid-cols-[1.1fr_1fr]">
        <div className="aspect-[3/2] animate-shimmer shimmer" />
        <div className="space-y-4 p-8">
          <div className="h-10 w-40 animate-shimmer rounded-md shimmer" />
          <div className="h-6 w-full animate-shimmer rounded shimmer" />
          <div className="h-4 w-5/6 animate-shimmer rounded shimmer" />
          <div className="h-4 w-2/3 animate-shimmer rounded shimmer" />
        </div>
      </div>
      <div className="mt-8 grid grid-cols-2 gap-3 xl:grid-cols-4">
        {[0, 1, 2, 3].map((i) => (
          <div key={i} className="h-36 animate-shimmer rounded-xl shimmer" />
        ))}
      </div>
    </div>
  );
}

function FailureNotice({
  sessionId,
  waterBodyId,
  message,
}: {
  sessionId: string;
  waterBodyId: string;
  message: string | null;
}) {
  const router = useRouter();
  const qc = useQueryClient();
  const remove = useMutation({
    mutationFn: () => api.deleteFailedSession(sessionId),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: queryKeys.allSessions });
      toast.success("Removed");
      router.push("/sessions");
    },
    onError: (error) =>
      toast.error("Could not remove it", {
        description: error instanceof Error ? error.message : undefined,
      }),
  });
  const cloudy = /cloud|no sentinel-2 image|haze/i.test(message ?? "");
  const interrupted = /interrupted/i.test(message ?? "");
  return (
    <section
      aria-label="Assessment stopped"
      className="flex flex-col items-center gap-6 rounded-2xl border border-border bg-card p-8 text-center sm:flex-row sm:text-left"
    >
      {cloudy ? <ArtCloudy className="w-44 shrink-0" /> : <ArtError className="w-44 shrink-0" />}
      <div className="space-y-3">
        <p className="eyebrow text-risk-high-fg dark:text-risk-high">This assessment stopped</p>
        <h2 className="text-xl font-semibold tracking-tight">
          {cloudy
            ? "The satellite could not see the water"
            : interrupted
              ? "The assessment was interrupted"
              : "Something went wrong"}
        </h2>
        <p className="max-w-prose text-sm leading-relaxed text-muted-foreground">
          {message?.trim() || "No reason was recorded. Run it again."}
        </p>
        <div className="flex flex-wrap justify-center gap-2 sm:justify-start">
          {cloudy ? (
            <AssessAgainButton
              waterBodyId={waterBodyId}
              label="Try 3 months, more cloud"
              lookbackDays={90}
              minCloud={60}
              size="sm"
            />
          ) : (
            <AssessAgainButton waterBodyId={waterBodyId} label="Run it again" size="sm" />
          )}
          <Button
            variant="outline"
            size="sm"
            disabled={remove.isPending}
            onClick={() => remove.mutate()}
          >
            <Trash2 className="size-3.5" aria-hidden /> Remove it
          </Button>
        </div>
      </div>
    </section>
  );
}

function NoAgentLayerNotice() {
  return (
    <Card className="border-amber-500/40 bg-amber-500/4">
      <CardContent className="flex items-start gap-3 p-5">
        <Mountain
          className="mt-0.5 size-5 shrink-0 text-amber-700 dark:text-amber-300"
          aria-hidden
        />
        <div className="space-y-1.5">
          <p className="font-medium text-foreground">
            We skipped the deeper analysis for this area
          </p>
          <p className="text-sm text-muted-foreground">
            The area you picked isn't water, so running the multi-agent layer wouldn't add anything
            useful — and would burn compute we'd rather spend on real water bodies. Pick a lake,
            river, or coastal patch and try again.
          </p>
          <Link
            href="/water-bodies"
            className="inline-flex items-center gap-1 text-sm font-medium text-emerald-700 hover:text-emerald-800 dark:text-emerald-300 dark:hover:text-emerald-200"
          >
            Pick another area
            <ArrowLeft className="size-3 rotate-180" aria-hidden />
          </Link>
        </div>
      </CardContent>
    </Card>
  );
}
