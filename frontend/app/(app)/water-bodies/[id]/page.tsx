"use client";

import dynamic from "next/dynamic";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { ArrowLeft, ChevronRight, Download } from "lucide-react";

import { FadeIn } from "@/components/motion/fade-in";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { DrinkingWaterBadge } from "@/components/water-body/drinking-water-badge";
import { DrinkingWaterToggle } from "@/components/water-body/drinking-water-toggle";
import { looksFrom, RiskHistoryChart } from "@/components/water-body/risk-history-chart";
import { SatelliteTrendCard } from "@/components/water-body/satellite-trend";
import { EmailWatch } from "@/components/water-body/email-watch";
import { WatchButton } from "@/components/water-body/watch-button";
import { WaterBodyActions } from "@/components/water-body/water-body-actions";
import { api } from "@/lib/api-client";
import type { RiskLevel } from "@/lib/api-types";
import { formatArea, formatDate, formatRelative } from "@/lib/format";
import { pointToLatLng } from "@/lib/location";
import { queryKeys } from "@/lib/query-keys";
import { cn } from "@/lib/utils";

const MiniMap = dynamic(() => import("@/components/map/mini-map").then((m) => m.MiniMap), {
  ssr: false,
});

const LEVEL_TEXT: Record<RiskLevel, string> = {
  low: "text-risk-low",
  medium: "text-risk-medium",
  high: "text-risk-high",
};

export default function WaterBodyDetail() {
  const params = useParams<{ id: string }>();
  const id = params.id;

  const waterBody = useQuery({
    queryKey: queryKeys.waterBody(id),
    queryFn: () => api.getWaterBody(id),
  });
  const sessions = useQuery({
    queryKey: queryKeys.sessions({ water_body_id: id }),
    queryFn: () => api.listSessions({ water_body_id: id, limit: 100 }),
  });

  if (!waterBody.data) {
    return (
      <div className="container max-w-5xl py-10 text-sm text-muted-foreground">
        Loading water body…
      </div>
    );
  }

  const wb = waterBody.data;
  const centroid = pointToLatLng(wb.centroid);
  const looks = looksFrom(sessions.data ?? []);
  const latest = looks.at(-1);
  const running = (sessions.data ?? []).filter(
    (s) => s.status === "processing" || s.status === "pending",
  );

  return (
    <div className="container max-w-7xl py-8 sm:py-10">
      <FadeIn>
        <Link
          href="/water-bodies"
          className="inline-flex items-center gap-1 font-mono text-2xs tracking-wider text-muted-foreground uppercase hover:text-foreground"
        >
          <ArrowLeft className="size-3" /> Water bodies
        </Link>
        <div className="mt-2 flex flex-wrap items-start justify-between gap-x-6 gap-y-4">
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
              <h1 className="font-display text-3xl tracking-tight sm:text-4xl">{wb.name}</h1>
              {wb.drinking_water_source ? <DrinkingWaterBadge /> : null}
            </div>
            <p className="mt-1 text-sm text-muted-foreground">
              {centroid ? (
                <span className="font-mono">
                  {centroid.lat.toFixed(3)}°, {centroid.lng.toFixed(3)}° ·{" "}
                </span>
              ) : null}
              {formatArea(wb.area_km2)} · added {formatDate(wb.created_at)}
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <WatchButton waterBodyId={wb.id} />
            <EmailWatch waterBodyId={wb.id} />
            <DrinkingWaterToggle waterBody={wb} />
            <WaterBodyActions waterBody={wb} />
          </div>
        </div>
      </FadeIn>

      <div className="mt-6 grid grid-cols-1 gap-6 sm:mt-8 lg:grid-cols-[2fr_1fr]">
        <section className="space-y-6 min-w-0">
          <FadeIn>
            <Card>
              <CardHeader className="flex flex-row flex-wrap items-end justify-between gap-3">
                <div>
                  <CardTitle>Risk over time</CardTitle>
                  <p className="mt-1 text-sm text-muted-foreground">
                    One point per satellite scene, on the 0–100 advisory scale.
                  </p>
                </div>
                {latest ? (
                  <p className="text-right">
                    <span
                      className={cn(
                        "font-display text-3xl tracking-tight tabular-nums",
                        LEVEL_TEXT[latest.level],
                      )}
                    >
                      {latest.score}
                    </span>
                    <span className="block text-xs text-muted-foreground">
                      <span className="capitalize">{latest.level}</span> · scene of{" "}
                      {formatDate(latest.sceneDate)}
                    </span>
                  </p>
                ) : null}
              </CardHeader>
              <CardContent>
                {sessions.isLoading ? (
                  <div className="h-64 animate-pulse rounded-md bg-surface-1" />
                ) : (
                  <RiskHistoryChart looks={looks} />
                )}
              </CardContent>
            </Card>
          </FadeIn>

          <FadeIn>
            <SatelliteTrendCard waterBodyId={wb.id} />
          </FadeIn>

          <FadeIn>
            <Card>
              <CardHeader className="flex flex-row items-center justify-between gap-3">
                <CardTitle>Satellite looks</CardTitle>
                {looks.length > 0 ? (
                  <a
                    href={api.assessmentsCsvUrl(wb.id)}
                    className="inline-flex items-center gap-1 font-mono text-2xs tracking-wider text-muted-foreground uppercase hover:text-foreground"
                  >
                    <Download className="size-3" aria-hidden /> CSV
                  </a>
                ) : null}
              </CardHeader>
              <CardContent>
                {running.length > 0 ? (
                  <p className="mb-3 rounded-md border border-aqua-500/30 bg-aqua-500/5 px-3 py-2 text-sm">
                    {running.length === 1
                      ? "An assessment is"
                      : `${running.length} assessments are`}{" "}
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
                    No assessments yet.{" "}
                    <Link href="/monitor" className="underline">
                      Assess it from the monitor
                    </Link>
                    .
                  </p>
                ) : null}
              </CardContent>
            </Card>
          </FadeIn>
        </section>

        <aside className="space-y-6 lg:sticky lg:top-6 lg:self-start">
          <FadeIn>
            <Card>
              <CardContent className="space-y-3 p-5">
                <p className="font-mono text-2xs tracking-wider text-muted-foreground uppercase">
                  Area of interest
                </p>
                <MiniMap polygon={wb.geometry} />
              </CardContent>
            </Card>
          </FadeIn>
        </aside>
      </div>
    </div>
  );
}
