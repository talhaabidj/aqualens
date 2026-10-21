"use client";

import { useQuery } from "@tanstack/react-query";
import { ArrowLeft, ArrowRight, ArrowUpRight, Check, Loader2 } from "lucide-react";
import { useRouter } from "next/navigation";
import { useMemo, useState } from "react";
import { toast } from "sonner";

import { GlyphUtility, GlyphWaterMap } from "@/components/art/glyphs";
import { Logo } from "@/components/chrome/logo";
import { MapSearch, type MapSearchPick } from "@/components/map/map-search";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Switch } from "@/components/ui/switch";
import { Slider } from "@/components/ui/slider";
import { useCreateSession } from "@/hooks/use-sessions";
import { api } from "@/lib/api-client";
import type { GeoJSONPolygon } from "@/lib/api-types";
import { parseCoords } from "@/lib/geocode";
import { polygonAreaKm2, polygonCentroid } from "@/lib/geo";
import { formatArea, formatDate } from "@/lib/format";
import { waterBodyTitle } from "@/lib/location";
import { useStoredState } from "@/hooks/use-stored-state";
import { DEFAULT_PREFS, PREFS_KEY, parsePrefs } from "@/lib/preferences";

/** The API's limit (backend MAX_AREA_KM2): about 50 km by 50 km. */
const MAX_AREA_KM2 = 2500;
import { getOperatorKey } from "@/lib/operator-key";
import { formatLatLng } from "@/lib/point";
import { queryKeys } from "@/lib/query-keys";
import { cn } from "@/lib/utils";
import { TermInfo } from "@/components/ui/term-info";

type Step = 1 | 2 | 3;

const STEPS: Record<Step, { label: string; hint: string }> = {
  1: { label: "Water", hint: "Which water to assess" },
  2: { label: "Dates", hint: "Which satellite images to consider" },
  3: { label: "Check", hint: "Confirm and start" },
};

/** One-click windows; the newest image inside the window with a clear view of the water is used. */
const PRESETS = [
  { days: 14, label: "2 weeks" },
  { days: 30, label: "1 month" },
  { days: 90, label: "3 months" },
] as const;

const today = () => new Date().toISOString().slice(0, 10);
const daysAgo = (n: number) => {
  const d = new Date();
  d.setDate(d.getDate() - n);
  return d.toISOString().slice(0, 10);
};

export function NewSessionWizard({
  polygon,
  polygonSource = "user_drawn",
  areaKm2,
  suggestedName,
  onSearchPick,
}: {
  polygon: GeoJSONPolygon | null;
  /** The area the map shows for this outline, so both read the same; worked out here if absent. */
  areaKm2?: number;
  /** Provenance stored with the water body, e.g. "jrc_gsw_snap" for a traced lake outline. */
  polygonSource?: string;
  /**
   * Name suggested by an upstream picker (e.g. the map search). Wins over
   * the centroid-derived default but never overrides something the user
   * has typed.
   */
  suggestedName?: string | null;
  /** Forwarded to the embedded search bar so picking a result drops the pin. */
  onSearchPick?: (pick: MapSearchPick) => void;
}) {
  const router = useRouter();
  const [step, setStep] = useState<Step>(1);
  // Asked on the last step: whether today's AI budget for public runs still has room.
  const aiBudget = useQuery({
    queryKey: queryKeys.aiBudget,
    queryFn: api.getAiBudget,
    enabled: step === 3 || Boolean(polygon),
    staleTime: 60_000,
  });
  // The operator's own runs are not limited by the budget.
  const budgetUsed = aiBudget.data?.ai_explanation_available === false && !getOperatorKey();
  const [name, setName] = useState("");
  const [nameEdited, setNameEdited] = useState(false);
  const [coordsInput, setCoordsInput] = useState("");
  const [startDate, setStartDate] = useState(daysAgo(30));
  const [endDate, setEndDate] = useState(today());
  const [cloud, setCloud] = useState(30);
  const [drinkingWater, setDrinkingWater] = useState(false);
  const createSession = useCreateSession();

  // Start from the window and cloud limit saved in Settings. The stored value arrives after
  // hydration (the server cannot read this browser's storage), so it is applied once, during render.
  const [prefs] = useStoredState(PREFS_KEY, DEFAULT_PREFS, parsePrefs);
  const [appliedPrefs, setAppliedPrefs] = useState(DEFAULT_PREFS);
  if (prefs !== appliedPrefs) {
    setAppliedPrefs(prefs);
    setStartDate(daysAgo(prefs.defaultLookbackDays));
    setCloud(prefs.defaultCloud);
  }

  // When the polygon or the suggested place name changes: mirror the centroid into the
  // coordinate field and pre-fill the AOI name with a stable location label (`Place name
  // (lat · lng)`, or `lat · lng` without a name), unless the user has edited the name.
  // Adjusted during render, not in an effect, so the form never shows a stale value.
  const [seen, setSeen] = useState<{
    polygon: typeof polygon;
    suggestedName: typeof suggestedName;
  } | null>(null); // null: nothing applied yet, so the first render fills the fields too
  if (seen === null || seen.polygon !== polygon || seen.suggestedName !== suggestedName) {
    setSeen({ polygon, suggestedName });
    if (polygon) {
      const [lng, lat] = polygonCentroid(polygon);
      if (seen?.polygon !== polygon) setCoordsInput(`${lat.toFixed(4)}, ${lng.toFixed(4)}`);
      if (!nameEdited) setName(waterBodyTitle({ name: suggestedName, lng, lat }));
    }
  }

  const applyCoords = () => {
    const parsed = parseCoords(coordsInput);
    if (!parsed) {
      toast.error("Enter coordinates as `lat, lng` in decimal degrees (e.g. 45.987, 9.252).");
      return;
    }
    onSearchPick?.({
      name: formatLatLng(parsed.lng, parsed.lat, 4),
      lng: parsed.lng,
      lat: parsed.lat,
      source: "coords",
    });
    toast.success("Pin moved to those coordinates.");
  };

  const area = useMemo(
    () => areaKm2 ?? (polygon ? polygonAreaKm2(polygon) : 0),
    [areaKm2, polygon],
  );

  const tooLarge = area > MAX_AREA_KM2;
  const canAdvance =
    step === 1
      ? Boolean(polygon) && name.trim().length > 0 && !tooLarge
      : step === 2
        ? startDate <= endDate
        : true;

  const submit = async () => {
    if (!polygon) return;
    try {
      const session = await createSession.mutateAsync({
        new_water_body: {
          name: name.trim(),
          geometry: polygon,
          source: polygonSource,
          drinking_water_source: drinkingWater,
        },
        start_date: startDate,
        end_date: endDate,
        max_cloud_cover: cloud,
      });
      toast.success("Assessment started");
      router.push(`/sessions/${session.id}`);
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Could not start the assessment");
    }
  };

  return (
    <div className="flex flex-col lg:h-full">
      <header className="border-b border-border px-5 py-4">
        <div className="group flex items-center gap-3">
          <GlyphWaterMap className="size-11" />
          <div className="min-w-0">
            <h1 className="text-lg font-semibold tracking-tight">New assessment</h1>
            <p className="text-sm text-muted-foreground">{STEPS[step].hint}</p>
          </div>
        </div>
        <ol className="mt-4 flex items-center gap-2" aria-label="Steps">
          {([1, 2, 3] as Step[]).map((s) => (
            <li
              key={s}
              className="flex flex-1 items-center gap-2"
              aria-current={step === s ? "step" : undefined}
            >
              <span
                className={cn(
                  "flex size-6 shrink-0 items-center justify-center rounded-full text-xs font-semibold transition-colors duration-300",
                  step > s
                    ? "bg-primary text-primary-foreground"
                    : step === s
                      ? "bg-primary/15 text-primary ring-2 ring-primary"
                      : "bg-secondary text-muted-foreground",
                )}
              >
                {step > s ? <Check className="size-3.5" aria-hidden /> : s}
              </span>
              <span
                className={cn(
                  "text-sm",
                  step === s ? "font-medium text-foreground" : "text-muted-foreground",
                )}
              >
                {STEPS[s].label}
              </span>
              {s < 3 ? (
                <span className="h-px flex-1 bg-border" aria-hidden>
                  <span
                    className="block h-px bg-primary transition-[width] duration-500"
                    style={{ width: step > s ? "100%" : "0%" }}
                  />
                </span>
              ) : null}
            </li>
          ))}
        </ol>
      </header>

      <div className="px-5 py-5 lg:flex-1 lg:overflow-y-auto">
        {step === 1 ? (
          <div className="space-y-5">
            <div className="space-y-2">
              <Label>Find the water</Label>
              <MapSearch onPick={(pick) => onSearchPick?.(pick)} />
            </div>
            <div className="space-y-2">
              <Label htmlFor="name">Name</Label>
              <Input
                id="name"
                placeholder="Name of the lake or reservoir"
                value={name}
                onChange={(e) => {
                  setName(e.target.value);
                  setNameEdited(true);
                }}
              />
              <div className="flex items-center justify-between gap-3 pt-1">
                <GlyphUtility className="size-9 shrink-0" />
                <div className="mr-auto">
                  <Label htmlFor="drinking-water" className="leading-snug">
                    Supplies drinking water
                  </Label>
                  {/* Outside the label, which is set in capitals: help text reads as a sentence. */}
                  <p className="inline-flex items-center gap-1 text-xs text-muted-foreground">
                    <span id="drinking-water-help">
                      Checked first for lab sampling, and its alerts stay on screen.
                    </span>
                    <TermInfo termKey="drinkingSource" />
                  </p>
                </div>
                <Switch
                  id="drinking-water"
                  aria-describedby="drinking-water-help"
                  checked={drinkingWater}
                  onCheckedChange={setDrinkingWater}
                />
              </div>
            </div>
            <details className="group space-y-2" open={false}>
              <summary className="cursor-pointer list-none text-sm font-medium text-primary marker:hidden">
                Enter coordinates instead
              </summary>
              <div className="space-y-2 mt-2">
                <Label htmlFor="coords">Coordinates</Label>
                <div className="flex gap-2">
                  <Input
                    id="coords"
                    placeholder="45.987, 9.252"
                    inputMode="decimal"
                    spellCheck={false}
                    autoComplete="off"
                    value={coordsInput}
                    onChange={(e) => setCoordsInput(e.target.value)}
                    onKeyDown={(e) => {
                      if (e.key === "Enter") {
                        e.preventDefault();
                        applyCoords();
                      }
                    }}
                    className="flex-1 font-mono"
                  />
                  <Button type="button" size="sm" variant="outline" onClick={applyCoords}>
                    Set pin
                  </Button>
                </div>
                <p className="text-xs text-muted-foreground">
                  Decimal degrees, latitude first, for example 45.987, 9.252.
                </p>
              </div>
            </details>
            <div className="space-y-2">
              <Label>Outline</Label>
              {polygon ? (
                <div className="rounded-md border border-border bg-surface-1 p-3 text-sm">
                  <p className="font-medium">Taken from the map</p>
                  <p className="text-muted-foreground">About {formatArea(area)}</p>
                  {tooLarge ? (
                    <p role="alert" className="mt-1 text-risk-high-fg dark:text-risk-high">
                      That is larger than {MAX_AREA_KM2.toLocaleString()} km² (about 50 km by 50
                      km). Draw a smaller outline around the part you sample.
                    </p>
                  ) : null}
                </div>
              ) : (
                <p className="rounded-md border border-dashed border-border bg-surface-1 p-3 text-sm text-muted-foreground">
                  Nothing picked yet. Tap a lake on the map to use its outline, or anywhere else for
                  a square around that point.
                </p>
              )}
            </div>
            {polygon ? (
              <p id="budget-note" className="text-sm text-muted-foreground">
                {budgetUsed
                  ? "Today's AI budget is used: the photo is still read and scored, with the standard summary instead of the AI's. "
                  : ""}
                About a minute, with photos from the last {lookbackLabel(startDate, endDate)}.
              </p>
            ) : null}
          </div>
        ) : null}

        {step === 2 ? (
          <div className="space-y-5">
            <div className="space-y-2">
              <Label>Look at images from the last</Label>
              <div className="flex flex-wrap gap-2">
                {PRESETS.map((preset) => {
                  const active = startDate === daysAgo(preset.days) && endDate === today();
                  return (
                    <Button
                      key={preset.days}
                      type="button"
                      size="sm"
                      variant={active ? "default" : "outline"}
                      aria-pressed={active}
                      onClick={() => {
                        setStartDate(daysAgo(preset.days));
                        setEndDate(today());
                      }}
                    >
                      {preset.label}
                    </Button>
                  );
                })}
              </div>
              <p className="text-xs text-muted-foreground">
                The newest image in that time with a clear view of the water is used. Or choose
                exact dates:
              </p>
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div className="space-y-2">
                <Label htmlFor="start">From</Label>
                <Input
                  id="start"
                  type="date"
                  value={startDate}
                  max={endDate}
                  onChange={(e) => setStartDate(e.target.value)}
                />
              </div>
              <div className="space-y-2">
                <Label htmlFor="end">To</Label>
                <Input
                  id="end"
                  type="date"
                  value={endDate}
                  min={startDate}
                  max={today()}
                  onChange={(e) => setEndDate(e.target.value)}
                />
              </div>
            </div>
            <div className="space-y-2">
              <div className="flex items-center justify-between">
                <Label>Most cloud allowed</Label>
                <span className="text-sm font-medium tabular-nums">{cloud} %</span>
              </div>
              <Slider
                min={0}
                max={80}
                step={1}
                value={[cloud]}
                onValueChange={(v) => setCloud(v[0] ?? 30)}
                aria-label="Maximum cloud cover"
              />
              <p className="text-xs text-muted-foreground">
                Images cloudier than this are skipped. Lower is stricter; if nothing qualifies,
                allow more cloud or a longer time.
              </p>
            </div>
          </div>
        ) : null}

        {step === 3 ? (
          <dl className="space-y-3 text-sm">
            <Row label="Water">{name || "—"}</Row>
            <Row label="Size">{formatArea(area)}</Row>
            <Row label="Images from">
              {formatDate(startDate)} to {formatDate(endDate)}
            </Row>
            <Row label="Most cloud allowed">{cloud} %</Row>
            <Row label="Photos">Free satellite photos (Sentinel-2, European Space Agency)</Row>
            <p className="pt-2 text-sm text-muted-foreground">
              It takes about a minute. You can leave the page; the result is saved.
            </p>
            {budgetUsed ? (
              <p
                role="status"
                className="rounded-md border border-border bg-secondary/60 p-3 text-sm text-foreground"
              >
                Today&apos;s AI budget for public assessments is used. This one still reads the
                satellite image and is scored the same way; the written explanation will be the
                standard one instead of the agents&apos;. The budget resets at midnight Pacific
                time.
              </p>
            ) : null}
          </dl>
        ) : null}
      </div>

      <footer className="sticky bottom-16 z-20 space-y-3 border-t border-border bg-surface-1/95 px-5 py-4 backdrop-blur-sm lg:static lg:bg-transparent lg:backdrop-blur-none">
        {step === 1 ? (
          <div className="flex items-center justify-between gap-3">
            <Button variant="outline" size="sm" disabled={!canAdvance} onClick={() => setStep(2)}>
              Choose dates
            </Button>
            <Button
              size="sm"
              disabled={!canAdvance || createSession.isPending}
              onClick={submit}
              aria-describedby={budgetUsed ? "budget-note" : undefined}
            >
              {createSession.isPending ? (
                <Loader2 className="size-3.5 animate-spin" aria-hidden />
              ) : null}
              {createSession.isPending ? "Starting…" : "Check this lake"}
              <ArrowRight className="size-3.5" />
            </Button>
          </div>
        ) : step === 2 ? (
          <div className="flex items-center justify-between gap-3">
            <Button
              variant="outline"
              size="sm"
              onClick={() => setStep((s) => (s > 1 ? ((s - 1) as Step) : s))}
            >
              <ArrowLeft className="size-3.5" />
              Back
            </Button>
            <Button
              size="sm"
              disabled={!canAdvance}
              onClick={() => setStep((s) => (s < 3 ? ((s + 1) as Step) : s))}
            >
              Continue
              <ArrowRight className="size-3.5" />
            </Button>
          </div>
        ) : (
          <>
            <button
              type="button"
              disabled={createSession.isPending || !polygon}
              onClick={submit}
              className="group relative flex w-full items-center gap-3 overflow-hidden rounded-full border border-aqua-500/40 bg-linear-to-r from-aqua-500/15 via-aqua-500/8 to-transparent px-3 py-2.5 text-left text-sm font-medium shadow-elev-2 transition-[transform,box-shadow,border-color] duration-200 ease-brand hover:-translate-y-0.5 hover:border-aqua-500/60 hover:shadow-elev-3 focus-visible:ring-4 focus-visible:ring-ring focus-visible:outline-hidden disabled:cursor-not-allowed disabled:opacity-60 disabled:hover:translate-y-0 disabled:hover:shadow-elev-2"
            >
              <span className="flex size-9 shrink-0 items-center justify-center">
                {createSession.isPending ? (
                  <Loader2 className="size-5 animate-spin text-aqua-500" />
                ) : (
                  <Logo showText={false} size="sm" />
                )}
              </span>
              <span className="flex flex-1 flex-col leading-tight">
                <span>{createSession.isPending ? "Starting…" : "Start assessment"}</span>
                <span className="eyebrow">Satellite image, then the risk and what it means</span>
              </span>
              <ArrowUpRight className="size-4 shrink-0 text-aqua-500 transition-transform group-hover:translate-x-0.5 group-hover:-translate-y-0.5" />
            </button>
            <Button
              variant="outline"
              size="sm"
              disabled={createSession.isPending}
              onClick={() => setStep(2)}
              className="w-full"
            >
              <ArrowLeft className="size-3.5" />
              Back
            </Button>
          </>
        )}
      </footer>
    </div>
  );
}

/** "30 days" for the window the quick start uses. */
function lookbackLabel(start: string, end: string): string {
  const days = Math.round((Date.parse(end) - Date.parse(start)) / 86_400_000);
  return `${days} days`;
}

function Row({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="flex items-baseline justify-between gap-3 border-b border-border/60 pb-2 last:border-b-0">
      <dt className="eyebrow">{label}</dt>
      <dd className="text-right">{children}</dd>
    </div>
  );
}
