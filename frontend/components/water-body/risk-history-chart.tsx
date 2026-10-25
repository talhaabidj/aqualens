"use client";

import {
  CartesianGrid,
  Line,
  LineChart,
  ReferenceArea,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import type { MonitoringSessionListItem, RestatementBrief, RiskLevel } from "@/lib/api-types";
import { formatDate } from "@/lib/format";

export type Look = {
  sceneDate: string;
  score: number;
  level: RiskLevel;
  /** The newest assessment of this scene. */
  sessionId: string;
  assessments: number;
  /** Lowest and highest score across the assessments of this scene. */
  range: [number, number];
  /** The newest assessment's restatement, when a science fix moved its published result. */
  restated?: RestatementBrief | null;
};

/** "Restated 17 Oct 2026: science 1.0.0 → 1.1.0, 34 → 22 (medium → low)". */
export function restatedText(look: Pick<Look, "restated" | "score">): string | null {
  const r = look.restated;
  if (!r) return null;
  const old = Math.round(r.old_score * 100);
  const levels = r.old_level === r.new_level ? "" : ` (${r.old_level} → ${r.new_level})`;
  return `Restated ${formatDate(r.at)}: science ${r.from_version} → ${r.to_version}, ${old} → ${look.score}${levels}`;
}

/**
 * One entry per satellite scene: re-assessing the same scene gives the same picture, so repeats
 * collapse into the newest assessment of that scene. Sessions arrive newest first.
 */
export function looksFrom(sessions: MonitoringSessionListItem[]): Look[] {
  const byScene = new Map<string, Look>();
  for (const s of sessions) {
    if (s.status !== "complete" || s.risk_score === null || !s.risk_level || !s.scene_capture_date)
      continue;
    const score = Math.round(s.risk_score * 100);
    const look = byScene.get(s.scene_capture_date);
    if (look) {
      look.assessments += 1;
      look.range = [Math.min(look.range[0], score), Math.max(look.range[1], score)];
    } else
      byScene.set(s.scene_capture_date, {
        sceneDate: s.scene_capture_date,
        score,
        level: s.risk_level,
        sessionId: s.id,
        assessments: 1,
        range: [score, score],
        restated: s.restated ?? null,
      });
  }
  return [...byScene.values()].sort((a, b) => a.sceneDate.localeCompare(b.sceneDate));
}

/**
 * True when two consecutive looks jump straight between Low and High. Lake Titicaca's Puno Bay read
 * High, Low, High, Low on four monthly images from the same satellite (QA doc 28, P0-3): wind,
 * floating plants and short blooms change the surface from one image to the next, and a visitor
 * who sees only the flips reads the tool as random.
 */
export function jumpsAcrossLevels(looks: Look[]): boolean {
  return looks.some((look, i) => {
    if (i === 0) return false;
    const pair = [looks[i - 1]!.level, look.level];
    return pair.includes("low") && pair.includes("high");
  });
}

/** Why this water's readings jump, and what to do about it. */
export function VariableReadingsNote() {
  return (
    <p className="mt-4 rounded-md border border-border bg-surface-1/60 p-3 text-sm text-foreground/85">
      Readings at this water jump between Low and High from one image to the next. Wind, floating
      plants and short-lived blooms change the surface within days, and on very clear, dark water a
      small difference in how each photo is corrected for haze moves the reading a long way. Read
      the run of results rather than one image, and confirm with a water sample before acting.
    </p>
  );
}

const BANDS = [
  { y1: 0, y2: 33, fill: "var(--risk-low)" },
  { y1: 33, y2: 66, fill: "var(--risk-medium)" },
  { y1: 66, y2: 100, fill: "var(--risk-high)" },
] as const;

/** The advisory score per satellite look, over the low / medium / high bands. */
export function RiskHistoryChart({ looks }: { looks: Look[] }) {
  if (looks.length === 0) {
    return (
      <p className="grid h-48 place-items-center text-center text-sm text-muted-foreground">
        No completed assessments yet.
      </p>
    );
  }
  const data = looks.map((l) => ({ ...l, x: new Date(l.sceneDate).getTime() }));
  const single = data.length === 1;
  const pad = single ? 15 * 86_400_000 : 0;
  return (
    <figure className="space-y-2">
      <div className="h-56 sm:h-64">
        <ResponsiveContainer width="100%" height="100%">
          <LineChart data={data} margin={{ top: 8, right: 12, bottom: 0, left: -18 }}>
            {BANDS.map((b) => (
              <ReferenceArea
                key={b.y1}
                y1={b.y1}
                y2={b.y2}
                fill={b.fill}
                fillOpacity={0.07}
                strokeOpacity={0}
                ifOverflow="hidden"
              />
            ))}
            <CartesianGrid strokeDasharray="2 4" stroke="var(--border)" vertical={false} />
            <XAxis
              dataKey="x"
              type="number"
              scale="time"
              domain={[(min: number) => min - pad, (max: number) => max + pad]}
              tickFormatter={(v: number) => formatDate(new Date(v))}
              stroke="var(--muted-foreground)"
              fontSize={10}
              tickCount={single ? 3 : 5}
            />
            <YAxis
              domain={[0, 100]}
              ticks={[0, 33, 66, 100]}
              stroke="var(--muted-foreground)"
              fontSize={10}
            />
            <Tooltip
              labelFormatter={(v) =>
                typeof v === "number" ? `Scene of ${formatDate(new Date(v))}` : ""
              }
              formatter={(value, _name, item) => {
                const look = (item as { payload?: Look } | undefined)?.payload;
                const note = look ? restatedText(look) : null;
                return [`${value ?? "–"} / 100${note ? ` · ${note}` : ""}`, "Risk score"];
              }}
              contentStyle={{
                background: "var(--popover)",
                border: "1px solid var(--border)",
                borderRadius: 8,
                fontFamily: "var(--font-mono)",
                fontSize: 11,
                // A restatement note is long; wrap it instead of running past the chart.
                whiteSpace: "normal",
                maxWidth: 280,
              }}
            />
            {/* Straight segments: the satellite saw the water on these days only, and a smoothed
                curve would draw a change between looks that nobody observed. Each dot carries
                the colour of its risk level. */}
            <Line
              type="linear"
              dataKey="score"
              stroke="var(--muted-foreground)"
              strokeOpacity={0.6}
              strokeWidth={2}
              dot={(props: { cx?: number; cy?: number; index?: number }) => {
                const look = data[props.index ?? 0];
                return (
                  <circle
                    key={`dot-${props.index}`}
                    cx={props.cx}
                    cy={props.cy}
                    r={5}
                    fill={look ? `var(--risk-${look.level})` : "var(--aqua-500)"}
                    stroke="var(--card)"
                    strokeWidth={2}
                  />
                );
              }}
              activeDot={{ r: 7 }}
              animationDuration={900}
              animationEasing="ease-out"
            />
          </LineChart>
        </ResponsiveContainer>
      </div>
      <figcaption className="flex flex-wrap items-center gap-x-4 gap-y-1 text-2xs text-muted-foreground">
        <span className="inline-flex items-center gap-1.5">
          <span className="size-2 rounded-sm bg-risk-low/40" aria-hidden /> Low &lt; 33
        </span>
        <span className="inline-flex items-center gap-1.5">
          <span className="size-2 rounded-sm bg-risk-medium/40" aria-hidden /> Medium 33–65
        </span>
        <span className="inline-flex items-center gap-1.5">
          <span className="size-2 rounded-sm bg-risk-high/40" aria-hidden /> High ≥ 66
        </span>
        {single ? <span>One satellite look so far; the line starts with the next one.</span> : null}
      </figcaption>
    </figure>
  );
}
