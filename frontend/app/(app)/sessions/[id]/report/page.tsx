"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { ArrowLeft } from "lucide-react";

import { LoadProblem } from "@/components/app/load-problem";
import { FadeIn } from "@/components/motion/fade-in";
import { DownloadReportButton } from "@/components/report/download-button";
import { AgentTraceCard } from "@/components/session/agent-trace";
import { AnalysisSummaryCard } from "@/components/session/analysis-summary-card";
import { IndexTable } from "@/components/session/index-table";
import { RiskCard, summaryQuotesLimitations } from "@/components/session/risk-card";
import { SceneMetadata } from "@/components/session/scene-metadata";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { useSession } from "@/hooks/use-sessions";
import { formatDate } from "@/lib/format";
import { pointToLatLng, waterBodyTitle } from "@/lib/location";

export default function ReportPage() {
  const params = useParams<{ id: string }>();
  const { data, error, refetch } = useSession(params.id);

  if (!data && error) {
    return (
      <div className="container max-w-4xl py-16">
        <LoadProblem
          error={error}
          what="report"
          back={{ href: "/sessions", label: "All assessments" }}
          onRetry={() => refetch()}
        />
      </div>
    );
  }

  if (!data) {
    return (
      <div className="container max-w-3xl py-10">
        <p className="text-sm text-muted-foreground">Loading report…</p>
      </div>
    );
  }
  const centroid = pointToLatLng(data.water_body.centroid);
  const locationLabel = waterBodyTitle({
    name: data.water_body.name,
    lat: centroid?.lat ?? null,
    lng: centroid?.lng ?? null,
  });

  return (
    <article className="container max-w-3xl py-10 print:py-0">
      <FadeIn>
        <header className="flex flex-wrap items-end justify-between gap-3 print:hidden">
          <Link
            href={`/sessions/${data.id}`}
            className="inline-flex items-center gap-1 eyebrow hover:text-foreground"
          >
            <ArrowLeft className="size-3.5" aria-hidden /> Back to the assessment
          </Link>
          <DownloadReportButton sessionId={data.id} />
        </header>
      </FadeIn>

      <FadeIn>
        <div className="space-y-2 mt-6 border-b border-border pb-6">
          <p className="eyebrow">Assessment report</p>
          <h1 className="text-4xl font-semibold tracking-tight">{locationLabel}</h1>
          <p className="text-muted-foreground">
            Satellite images from {formatDate(data.start_date)} to {formatDate(data.end_date)}
          </p>
        </div>
      </FadeIn>

      {/* The cards are h3; these keep the outline h1 → h2 → h3 for screen readers. */}
      <h2 className="sr-only">Result</h2>
      {data.risk ? (
        <FadeIn>
          <div className="mt-8">
            <RiskCard
              risk={data.risk}
              hideLimitations={summaryQuotesLimitations(data.risk, data.citizen_summary)}
            />
          </div>
        </FadeIn>
      ) : null}

      {data.citizen_summary ? (
        <FadeIn>
          <div className="mt-8">
            <AnalysisSummaryCard summary={data.citizen_summary} />
          </div>
        </FadeIn>
      ) : null}

      <h2 className="sr-only">How it was measured</h2>
      <FadeIn>
        <div className="mt-8">
          <SceneMetadata session={data} />
        </div>
      </FadeIn>

      {data.indices.length > 0 ? (
        <FadeIn>
          <div className="mt-8">
            <IndexTable indices={data.indices} />
          </div>
        </FadeIn>
      ) : null}

      <FadeIn>
        <div className="mt-8">
          <AgentTraceCard
            sessionId={data.id}
            sessionStatus={data.status}
            modelId={data.risk?.model_id}
          />
        </div>
      </FadeIn>

      {data.evidence.length > 0 ? (
        <FadeIn>
          <div className="mt-8">
            <Card>
              <CardHeader>
                <CardTitle>Field evidence</CardTitle>
              </CardHeader>
              <CardContent className="space-y-3">
                {data.evidence.map((ev) => (
                  <div
                    key={ev.id}
                    className="rounded-sm border border-border bg-surface-1 p-3 text-sm"
                  >
                    <p>
                      <span className="font-medium">{ev.water_color} water</span> · {ev.odor} odor ·
                      algae {ev.algae_present ? "yes" : "no"}
                    </p>
                    <p className="text-xs text-muted-foreground">
                      Dead fish: {ev.dead_fish_count} · Rainfall: {ev.rainfall_mm.toFixed(1)} mm ·
                      Complaints: {ev.complaints_count}
                    </p>
                    {ev.notes ? <p className="mt-1 italic">{ev.notes}</p> : null}
                  </div>
                ))}
              </CardContent>
            </Card>
          </div>
        </FadeIn>
      ) : null}

      <footer className="mt-12 border-t border-border pt-6 text-xs text-muted-foreground">
        AquaLens · advisory only · Sentinel-2 imagery © European Union, contains modified Copernicus
        Sentinel data accessed via the Microsoft Planetary Computer.
      </footer>
    </article>
  );
}
