"use client";

import { Droplets, Leaf, Zap } from "lucide-react";

import { Card, CardContent } from "@/components/ui/card";
import type { Footprint } from "@/lib/api-types";
import { cn } from "@/lib/utils";

export const LED_W = 10;

export function fmt(value: number, unit: string): string {
  const digits = value < 0.1 ? 3 : value < 10 ? 2 : 1;
  return `${value.toFixed(digits)} ${unit}`;
}

/**
 * The measured environmental cost of this one assessment (SCI, ISO/IEC 21031), with the 90 %
 * interval from the Monte Carlo receipt. Water monitoring should show its own footprint.
 */
export function FootprintCard({ footprint }: { footprint: Footprint }) {
  const { co2e_g: co2, water_ml: water, energy_wh: energy } = footprint;
  const parts = [
    { key: "Gemini", value: footprint.llm_co2e_g, className: "bg-sky-500/80" },
    { key: "Compute", value: footprint.compute_co2e_g, className: "bg-emerald-500/80" },
    { key: "Hardware", value: footprint.embodied_co2e_g, className: "bg-amber-500/80" },
  ];
  const total = parts.reduce((sum, p) => sum + p.value, 0) || 1;
  const ledMinutes = (energy.median / LED_W) * 60;

  return (
    <Card>
      <CardContent className="space-y-4 p-5">
        <div className="flex items-center justify-between">
          <p className="font-mono text-2xs uppercase tracking-wider text-muted-foreground">
            This assessment's footprint
          </p>
          <Leaf className="h-4 w-4 text-emerald-500" aria-hidden />
        </div>

        <div>
          <p className="font-display text-3xl tabular-nums tracking-tight">
            {fmt(co2.median, "g")}
            <span className="ms-1 text-base text-muted-foreground">CO₂e</span>
          </p>
          <p className="text-xs text-muted-foreground">
            90 % range {fmt(co2.p5, "g")}–{fmt(co2.p95, "g")}
          </p>
        </div>

        <dl className="grid grid-cols-2 gap-3 text-sm">
          <div className="flex items-start gap-2">
            <Droplets className="mt-0.5 h-4 w-4 shrink-0 text-sky-500" aria-hidden />
            <div>
              <dt className="text-xs text-muted-foreground">Water</dt>
              <dd className="tabular-nums">{fmt(water.median, "mL")}</dd>
            </div>
          </div>
          <div className="flex items-start gap-2">
            <Zap className="mt-0.5 h-4 w-4 shrink-0 text-amber-500" aria-hidden />
            <div>
              <dt className="text-xs text-muted-foreground">Energy</dt>
              <dd className="tabular-nums">{fmt(energy.median, "Wh")}</dd>
            </div>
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

        <p className="text-xs text-muted-foreground">
          About the energy of a {LED_W} W LED bulb for {Math.max(1, Math.round(ledMinutes))} minute
          {Math.round(ledMinutes) === 1 ? "" : "s"}. {footprint.llm_calls} Gemini call
          {footprint.llm_calls === 1 ? "" : "s"}
          {footprint.llm_tokens !== null ? `, ${footprint.llm_tokens.toLocaleString()} tokens` : ""}
          ; grid {footprint.grid_g_per_kwh} g/kWh ({footprint.region}).
        </p>
        <details className="text-2xs text-muted-foreground">
          <summary className="cursor-pointer select-none">How this is measured</summary>
          <p className="mt-1">{footprint.method}. Sources:</p>
          <ul className="mt-1 list-disc space-y-0.5 ps-4">
            {footprint.sources.map((s) => (
              <li key={s}>{s}</li>
            ))}
          </ul>
        </details>
      </CardContent>
    </Card>
  );
}
