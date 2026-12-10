"use client";

import { useQuery } from "@tanstack/react-query";
import { Info, TriangleAlert } from "lucide-react";

import { GlyphLandUse, GlyphPicture, GlyphRain, GlyphTemperature } from "@/components/art/glyphs";
import { SectionCard } from "@/components/app/section-card";
import { Skeleton } from "@/components/ui/skeleton";
import { api } from "@/lib/api-client";
import type { SessionDrivers, UUID } from "@/lib/api-types";
import { formatDate } from "@/lib/format";
import { queryKeys } from "@/lib/query-keys";
import { cn } from "@/lib/utils";

const WARM_C = 25;
const SCALE_MIN_C = 0;
const SCALE_MAX_C = 35;

export function DriversCard({ sessionId }: { sessionId: UUID }) {
  const query = useQuery({
    queryKey: queryKeys.drivers(sessionId),
    queryFn: () => api.getDrivers(sessionId),
    staleTime: 60 * 60 * 1000,
    retry: 1,
  });
  return (
    <SectionCard
      id="drivers-heading"
      glyph={GlyphPicture}
      title="Around this image"
      lead="Rain, water temperature and the land around explain a reading; they never change the score."
    >
      {query.isPending ? (
        <div
          className="grid grid-cols-1 gap-4 sm:grid-cols-2"
          role="status"
          aria-busy="true"
          aria-label="Loading"
        >
          <Skeleton className="h-36" />
          <Skeleton className="h-36" />
        </div>
      ) : query.isError || !query.data ? (
        <p className="text-sm text-muted-foreground">
          Weather and temperature data could not be loaded right now.
        </p>
      ) : (
        <DriversView drivers={query.data} />
      )}
    </SectionCard>
  );
}

export function DriversView({ drivers }: { drivers: SessionDrivers }) {
  const { rainfall: rain, water_temperature: temp } = drivers;
  const land = drivers.land_use ?? null;
  return (
    <div className="space-y-5">
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
        <Tile glyph={GlyphRain} title="Rain, 7 days before">
          {rain && rain.days_with_data > 0 ? (
            <>
              <p className="text-3xl font-semibold tracking-tight tabular-nums">
                {rain.total_mm.toFixed(rain.total_mm < 10 ? 1 : 0)}
                <span className="ml-1 text-base text-muted-foreground">mm</span>
              </p>
              <RainBars daily={rain.daily} />
              <p className="mt-2 text-2xs text-muted-foreground">
                to {formatDate(rain.end)}
                {rain.days_with_data < rain.daily.length
                  ? ` · ${rain.daily.length - rain.days_with_data} day(s) not yet published`
                  : ""}{" "}
                · NASA POWER
              </p>
            </>
          ) : (
            <Unavailable text={drivers.unavailable.rainfall ?? "No rainfall data yet."} />
          )}
        </Tile>
        <Tile glyph={GlyphTemperature} title="Water surface temperature">
          {temp ? (
            <>
              <p className="text-3xl font-semibold tracking-tight tabular-nums">
                {temp.celsius.toFixed(1)}
                <span className="ml-1 text-base text-muted-foreground">°C</span>
              </p>
              <TemperatureScale celsius={temp.celsius} />
              <p className="mt-2 text-2xs text-muted-foreground">
                {temp.celsius_p10.toFixed(1)}–{temp.celsius_p90.toFixed(1)} °C across the lake ·{" "}
                {temp.platform.replace("landsat-", "Landsat ")} · {formatDate(temp.acquired)} (
                {temp.days_from_scene === 0
                  ? "same day"
                  : `${Math.abs(temp.days_from_scene)} day${Math.abs(temp.days_from_scene) === 1 ? "" : "s"} ${temp.days_from_scene > 0 ? "after" : "before"}`}
                )
              </p>
            </>
          ) : (
            <Unavailable text={drivers.unavailable.temperature ?? "No thermal view yet."} />
          )}
        </Tile>
        <Tile glyph={GlyphLandUse} title="Land within 1 km">
          {land ? (
            <>
              <p className="text-3xl font-semibold tracking-tight tabular-nums">
                {Math.round(land.pressure_share * 100)}
                <span className="ml-1 text-base text-muted-foreground">% fields or built-up</span>
              </p>
              <LandBar shares={land.shares} />
              <p className="mt-2 text-2xs text-muted-foreground">
                ESA WorldCover 2021 (10 m) · CC BY 4.0
              </p>
            </>
          ) : (
            <Unavailable text={drivers.unavailable.land_use ?? "No land-cover data."} />
          )}
        </Tile>
      </div>
      {drivers.notes.length > 0 ? (
        <ul className="space-y-2">
          {drivers.notes.map((note) => (
            <li
              key={note.driver + note.text}
              className={cn(
                "flex gap-2 rounded-md border p-3 text-sm",
                note.level === "watch"
                  ? "border-risk-medium/40 bg-risk-medium/10"
                  : "border-border bg-surface-1",
              )}
            >
              {note.level === "watch" ? (
                <TriangleAlert className="mt-0.5 h-4 w-4 shrink-0" aria-hidden />
              ) : (
                <Info className="mt-0.5 h-4 w-4 shrink-0 text-muted-foreground" aria-hidden />
              )}
              <span>
                <span className="sr-only">
                  {note.level === "watch" ? "Worth watching: " : "Note: "}
                </span>
                {note.text}
              </span>
            </li>
          ))}
        </ul>
      ) : null}
    </div>
  );
}

const LAND_COLOURS: Record<string, string> = {
  cropland: "bg-amber-400",
  "built-up": "bg-rose-400",
  "tree cover": "bg-emerald-500",
  grassland: "bg-lime-400",
  shrubland: "bg-teal-400",
  "herbaceous wetland": "bg-sky-400",
};

/** The main land-cover classes in the ring as one stacked bar, largest first, with a legend. */
function LandBar({ shares }: { shares: Record<string, number> }) {
  const top = Object.entries(shares).slice(0, 4);
  return (
    <div className="mt-2">
      <div className="flex h-2 overflow-hidden rounded-full bg-muted" aria-hidden>
        {top.map(([name, share]) => (
          <span
            key={name}
            className={cn("h-full", LAND_COLOURS[name] ?? "bg-muted-foreground")}
            style={{ width: `${share * 100}%` }}
          />
        ))}
      </div>
      <ul className="mt-2 grid grid-cols-1 gap-x-3 gap-y-0.5 text-2xs text-muted-foreground @[15rem]:grid-cols-2">
        {top.map(([name, share]) => (
          <li key={name} className="flex items-center gap-1.5">
            <span
              className={cn("size-1.5 rounded-full", LAND_COLOURS[name] ?? "bg-muted-foreground")}
              aria-hidden
            />
            {name} {Math.round(share * 100)}%
          </li>
        ))}
      </ul>
    </div>
  );
}

function Tile({
  glyph: Glyph,
  title,
  children,
}: {
  glyph: React.ComponentType<{ className?: string }>;
  title: string;
  children: React.ReactNode;
}) {
  return (
    <section className="group @container lift rounded-xl border border-border bg-surface-1 p-4">
      <h3 className="flex flex-col items-start gap-2 eyebrow">
        <Glyph className="size-9" />
        {title}
      </h3>
      <div className="mt-2">{children}</div>
    </section>
  );
}

type RainDays = NonNullable<SessionDrivers["rainfall"]>["daily"];

function RainBars({ daily }: { daily: RainDays }) {
  const max = Math.max(5, ...daily.map((d) => d.mm ?? 0));
  return (
    <>
      {/* Each column fills the chart's height, so a bar's percentage height has something to
          be a percentage of (with items-end the columns were content-high and no bar showed). */}
      <div className="mt-3 flex h-12 gap-1" aria-hidden>
        {daily.map((d) => (
          <div key={d.day} className="flex h-full flex-1 flex-col items-center justify-end">
            <div
              className={cn("w-full rounded-sm", d.mm === null ? "h-1 bg-border" : "bg-sky-500/70")}
              style={d.mm === null ? undefined : { height: `${Math.max(4, (d.mm / max) * 100)}%` }}
            />
          </div>
        ))}
      </div>
      <ul className="sr-only">
        {daily.map((d) => (
          <li key={d.day}>
            {formatDate(d.day)}: {d.mm === null ? "no data" : `${d.mm} mm`}
          </li>
        ))}
      </ul>
    </>
  );
}

function TemperatureScale({ celsius }: { celsius: number }) {
  const pct = (c: number) =>
    `${Math.min(100, Math.max(0, ((c - SCALE_MIN_C) / (SCALE_MAX_C - SCALE_MIN_C)) * 100))}%`;
  return (
    <div
      className="relative mt-4 h-2 rounded-full bg-linear-to-r from-sky-500/60 via-emerald-500/60 to-amber-500/70"
      aria-hidden
    >
      <div
        className="absolute -top-1 h-4 w-0.5 bg-muted-foreground/70"
        style={{ left: pct(WARM_C) }}
        title="25 °C"
      />
      <div
        className="absolute -top-1.5 h-5 w-5 -translate-x-1/2 rounded-full border-2 border-background bg-foreground"
        style={{ left: pct(celsius) }}
      />
    </div>
  );
}

function Unavailable({ text }: { text: string }) {
  return <p className="mt-2 text-sm text-muted-foreground">{text}</p>;
}
