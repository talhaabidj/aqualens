"use client";

import { Droplets, Leaf, Recycle, Zap } from "lucide-react";
import Link from "next/link";

import { Card, CardContent } from "@/components/ui/card";
import type { Footprint, UUID } from "@/lib/api-types";
import { cn } from "@/lib/utils";

export const LED_W = 10;

/** How long a {LED_W} W LED runs on `wh`: seconds under 90 s, else whole minutes, pluralised. */
export function ledDuration(wh: number): string {
  const seconds = (wh / LED_W) * 3600;
  if (seconds < 90) {
    const n = Math.max(1, Math.round(seconds));
    return `${n} second${n === 1 ? "" : "s"}`;
  }
  const n = Math.round(seconds / 60);
  return `${n} minute${n === 1 ? "" : "s"}`;
}

export function fmt(value: number, unit: string): string {
  const digits = value < 0.1 ? 3 : value < 10 ? 2 : 1;
  return `${value.toFixed(digits)} ${unit}`;
}

/** Bytes as KB or MB, one decimal: what the imagery provider's files cost to read. */
export function fmtBytes(bytes: number): string {
  // Switch to MB where the KB figure would round to 1000.
  if (bytes >= 999_500) return `${(bytes / 1e6).toFixed(1)} MB`;
  return `${Math.max(1, Math.round(bytes / 1e3))} KB`;
}

/**
 * The measured environmental cost of this one assessment (SCI, ISO/IEC 21031), with the 90 %
 * interval from the Monte Carlo receipt. Water monitoring should show its own footprint.
 */
export function FootprintCard({
  footprint,
  reusedFrom = null,
}: {
  footprint: Footprint;
  /** Session whose explanation this assessment reused, when nothing had changed. */
  reusedFrom?: UUID | null;
}) {
  const { co2e_g: co2, water_ml: water, energy_wh: energy } = footprint;
  const parts = [
    { key: "Gemini", value: footprint.llm_co2e_g, className: "bg-sky-500/80" },
    { key: "Compute", value: footprint.compute_co2e_g, className: "bg-emerald-500/80" },
    { key: "Hardware", value: footprint.embodied_co2e_g, className: "bg-amber-500/80" },
    // Receipts before method 1.1.0 did not count the imagery bytes.
    {
      key: "Imagery transfer",
      value: footprint.transfer_co2e_g ?? 0,
      className: "bg-violet-500/80",
    },
  ].filter((p) => p.key !== "Imagery transfer" || footprint.transfer_co2e_g !== undefined);
  const total = parts.reduce((sum, p) => sum + p.value, 0) || 1;

  return (
    <Card>
      <CardContent className="space-y-4 p-5">
        <div className="flex items-center justify-between">
          <p className="eyebrow">This assessment's footprint</p>
          <Leaf className="h-4 w-4 text-emerald-500" aria-hidden />
        </div>

        <div>
          <p className="text-3xl font-semibold tracking-tight tabular-nums">
            {fmt(co2.median, "g")}
            <span className="ms-1 text-base text-muted-foreground">CO₂e</span>
          </p>
          <p className="text-xs text-muted-foreground">
            90 % range {fmt(co2.p5, "g")}–{fmt(co2.p95, "g")}
          </p>
        </div>

        <dl className="grid grid-cols-2 gap-3 text-sm">
          {/* One grouping div per pair (all a <dl> may contain); the icon sits in its own column. */}
          <div className="grid grid-cols-[auto_1fr] items-start gap-x-2">
            <Droplets className="row-span-2 mt-0.5 h-4 w-4 shrink-0 text-sky-500" aria-hidden />
            <dt className="text-xs text-muted-foreground">Water</dt>
            <dd className="tabular-nums">{fmt(water.median, "mL")}</dd>
          </div>
          <div className="grid grid-cols-[auto_1fr] items-start gap-x-2">
            <Zap className="row-span-2 mt-0.5 h-4 w-4 shrink-0 text-amber-500" aria-hidden />
            <dt className="text-xs text-muted-foreground">Energy</dt>
            <dd className="tabular-nums">{fmt(energy.median, "Wh")}</dd>
          </div>
        </dl>

        <div>
          <div
            className="flex h-2 overflow-hidden rounded-full bg-surface-2"
            role="img"
            aria-label={parts
              .map((p) => `${p.key} ${Math.round((p.value / total) * 100)}%`)
              .join(", ")}
          >
            {parts.map((p) => (
              <div
                key={p.key}
                className={cn("h-full", p.className)}
                style={{ width: `${(p.value / total) * 100}%` }}
              />
            ))}
          </div>
          <ul className="mt-2 flex flex-wrap gap-x-3 gap-y-1 text-2xs text-muted-foreground">
            {parts.map((p) => (
              <li key={p.key} className="inline-flex items-center gap-1">
                <span className={cn("h-2 w-2 rounded-full", p.className)} aria-hidden />
                {p.key} {Math.round((p.value / total) * 100)}%
              </li>
            ))}
          </ul>
        </div>

        {reusedFrom ? (
          <p className="flex items-start gap-2 rounded-md bg-emerald-500/10 p-3 text-xs">
            <Recycle className="mt-0.5 h-4 w-4 shrink-0 text-emerald-500" aria-hidden />
            <span>
              No Gemini call. The scene and score match an earlier assessment exactly, so its
              explanation was reused.{" "}
              <Link href={`/sessions/${reusedFrom}`} className="underline underline-offset-2">
                See that assessment
              </Link>
            </span>
          </p>
        ) : null}

        <p className="text-xs text-muted-foreground">
          About the energy of a {LED_W} W LED bulb for {ledDuration(energy.median)}.{" "}
          {footprint.llm_calls} Gemini call
          {footprint.llm_calls === 1 ? "" : "s"}
          {footprint.llm_tokens !== null ? `, ${footprint.llm_tokens.toLocaleString()} tokens` : ""}
          ; grid {footprint.grid_g_per_kwh} g/kWh ({footprint.region}).
          {footprint.provider_bytes === undefined
            ? ""
            : footprint.provider_bytes === 0
              ? " No imagery read: the scene cut came from the cache."
              : ` ${fmtBytes(footprint.provider_bytes)} read from the imagery provider, not a whole scene (about 1.3 GB).`}
        </p>
        <details className="text-2xs text-muted-foreground">
          <summary className="cursor-pointer select-none">How this is measured</summary>
          <p className="mt-1">{footprint.method}. Sources:</p>
          <ul className="space-y-0.5 mt-1 list-disc ps-4">
            {footprint.sources.map((s) => (
              <li key={s}>{s}</li>
            ))}
          </ul>
        </details>
      </CardContent>
    </Card>
  );
}
