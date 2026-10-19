/**
 * AquaLens glyphs: the small pictures for features, the engine and outputs.
 *
 * One system with the spot illustrations (illustrations.tsx): a 56 x 56 rounded tile with a soft
 * tonal gradient (--glyph-<tone>-a/b, per theme), a detailed flat drawing inside with the same
 * 1.6 px --art-ink outline and --art-* palette, and a highlight. Inside a `group`, the drawing
 * lifts slightly on hover. Decorative by default (aria-hidden); pass `label` when it stands alone.
 */
import type { ReactNode, SVGProps } from "react";

import { cn } from "@/lib/utils";

type Tone = "aqua" | "sky" | "green" | "amber" | "violet" | "rose";
type GlyphProps = { className?: string; label?: string };

const INK = {
  stroke: "var(--art-ink)",
  strokeWidth: 1.6,
  strokeLinecap: "round",
  strokeLinejoin: "round",
} as const satisfies SVGProps<SVGPathElement>;

function Tile({
  tone,
  className,
  label,
  children,
}: GlyphProps & { tone: Tone; children: ReactNode }) {
  const id = `aqg-${tone}`;
  return (
    <svg
      viewBox="0 0 56 56"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      className={cn("size-14 shrink-0", className)}
      {...(label ? { role: "img", "aria-label": label } : { "aria-hidden": true })}
    >
      <defs>
        <linearGradient id={id} x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" style={{ stopColor: `var(--glyph-${tone}-a)` }} />
          <stop offset="1" style={{ stopColor: `var(--glyph-${tone}-b)` }} />
        </linearGradient>
      </defs>
      <rect x="1" y="1" width="54" height="54" rx="15" fill={`url(#${id})`} />
      <rect x="1" y="1" width="54" height="54" rx="15" stroke="var(--glyph-edge)" />
      <ellipse cx="17" cy="9" rx="14" ry="5" fill="var(--art-paper)" opacity="0.28" />
      <g
        className="transition-transform duration-300 ease-[var(--ease-spring)] group-hover:-translate-y-0.5 group-hover:scale-[1.04] motion-reduce:transition-none"
        style={{ transformBox: "fill-box", transformOrigin: "center" }}
      >
        {children}
      </g>
    </svg>
  );
}

function MiniLake({ x = 0, y = 0, s = 1 }: { x?: number; y?: number; s?: number }) {
  return (
    <path
      transform={`translate(${x} ${y}) scale(${s})`}
      d="M1 7c1.5-4 6-5.5 10-4.5 3.5 1 6-1 9 .5 3 1.5 3 5.5-.5 7-3 1.2-7 .6-10 1.7C5.5 12.9 1.6 12 1 10c-.2-1 0-2 0-3Z"
      fill="var(--art-water)"
      {...INK}
    />
  );
}

/* --------------------------------------------------------------------------------------------- */
/* The engine: the water, the image, the indices, the score                                       */
/* --------------------------------------------------------------------------------------------- */

export function GlyphWaterMap(p: GlyphProps) {
  return (
    <Tile tone="aqua" {...p}>
      <path d="M11 17 21 13l12 4 12-4v26l-12 4-12-4-10 4Z" fill="var(--art-paper)" {...INK} />
      <path d="M21 13v26M33 17v26" stroke="var(--art-ink)" strokeOpacity="0.25" strokeWidth="1.4" />
      <MiniLake x={14} y={26} s={1.05} />
      <path
        d="M31 33.5c-3.4-4.3-5.2-6.8-5.2-9.2a5.2 5.2 0 0 1 10.4 0c0 2.4-1.8 4.9-5.2 9.2Z"
        fill="var(--art-alert)"
        {...INK}
      />
      <circle cx="31" cy="24.2" r="1.9" fill="var(--art-paper)" />
    </Tile>
  );
}

export function GlyphSatelliteImage(p: GlyphProps) {
  return (
    <Tile tone="sky" {...p}>
      <rect x="9" y="27" width="20" height="19" rx="3" fill="var(--art-land)" {...INK} />
      <MiniLake x={11} y={32} s={0.75} />
      <path
        d="M24 26l7-7M28 29l7-6"
        stroke="var(--art-sun)"
        strokeWidth="1.6"
        strokeDasharray="2 2.5"
        strokeLinecap="round"
      />
      <g transform="translate(35.5 18) rotate(-35) scale(0.86)">
        <rect x="-15" y="-3.5" width="9" height="7" rx="1" fill="var(--art-panel)" {...INK} />
        <rect x="6" y="-3.5" width="9" height="7" rx="1" fill="var(--art-panel)" {...INK} />
        <path d="M-10.5 -3.5v7M10.5 -3.5v7" stroke="var(--art-metal)" strokeWidth="1" />
        <rect x="-4.5" y="-5" width="9" height="10" rx="2" fill="var(--art-metal)" {...INK} />
        <circle cx="0" cy="7" r="1.8" fill="var(--art-sun)" {...INK} strokeWidth="1.2" />
      </g>
    </Tile>
  );
}

export function GlyphSpectralBands(p: GlyphProps) {
  const bars = [
    { x: 29, h: 9, c: "var(--art-water-deep)" },
    { x: 32.4, h: 15, c: "var(--art-water)" },
    { x: 35.8, h: 7, c: "var(--art-leaf)" },
    { x: 39.2, h: 19, c: "var(--art-sun)" },
    { x: 42.6, h: 12, c: "var(--art-alert)" },
    { x: 46, h: 5, c: "var(--art-panel)" },
  ];
  return (
    <Tile tone="green" {...p}>
      <path d="M6 30.5 15 28" stroke="var(--art-sun)" strokeWidth="2.6" strokeLinecap="round" />
      <path d="M11 41 19.5 16 28 41Z" fill="var(--art-water-light)" {...INK} />
      <path
        d="M17 24.5 21 37"
        stroke="var(--art-paper)"
        strokeWidth="1.4"
        strokeLinecap="round"
        opacity="0.8"
      />
      {bars.map((b) => (
        <rect key={b.x} x={b.x} y={41 - b.h} width="2.6" height={b.h} rx="1.1" fill={b.c} />
      ))}
      <path d="M27.5 41.5h21" {...INK} />
    </Tile>
  );
}

export function GlyphGauge(p: GlyphProps) {
  return (
    <Tile tone="amber" {...p}>
      <path
        d="M12 34a16 16 0 0 1 7.2-13.4"
        stroke="var(--risk-low)"
        strokeWidth="5"
        strokeLinecap="round"
      />
      <path
        d="M23.4 18.7a16 16 0 0 1 9.2 0"
        stroke="var(--risk-medium)"
        strokeWidth="5"
        strokeLinecap="round"
      />
      <path
        d="M36.8 20.6A16 16 0 0 1 44 34"
        stroke="var(--risk-high)"
        strokeWidth="5"
        strokeLinecap="round"
      />
      <path d="M28 34 20.5 24" {...INK} strokeWidth="2.6" />
      <circle cx="28" cy="34" r="3.2" fill="var(--art-ink)" />
      <rect x="20" y="39.5" width="16" height="7" rx="2.5" fill="var(--art-paper)" {...INK} />
      <path
        d="M24 43h8"
        stroke="var(--art-ink)"
        strokeOpacity="0.45"
        strokeWidth="1.6"
        strokeLinecap="round"
      />
    </Tile>
  );
}

/* --------------------------------------------------------------------------------------------- */
/* The agents                                                                                     */
/* --------------------------------------------------------------------------------------------- */

const STAR = "M0 -6.5C0.8 -2 2 -0.8 6.5 0 2 0.8 0.8 2 0 6.5-0.8 2-2 0.8-6.5 0-2-0.8-0.8-2 0-6.5Z";

export function GlyphAgents(p: GlyphProps) {
  const nodes = [
    { x: 28, y: 13.5, c: "var(--art-water)" },
    { x: 41.8, y: 23.5, c: "var(--art-water-light)" },
    { x: 36.5, y: 40, c: "var(--art-sun)" },
    { x: 19.5, y: 40, c: "var(--art-panel)" },
    { x: 14.2, y: 23.5, c: "var(--art-leaf)" },
  ];
  return (
    <Tile tone="violet" {...p}>
      {nodes.map((n) => (
        <path
          key={`l${n.x}`}
          d={`M28 28 ${n.x} ${n.y}`}
          stroke="var(--art-ink)"
          strokeOpacity="0.35"
          strokeWidth="1.4"
        />
      ))}
      {nodes.map((n) => (
        <circle key={`c${n.x}`} cx={n.x} cy={n.y} r="4.4" fill={n.c} {...INK} />
      ))}
      <path
        d={STAR}
        transform="translate(28 28) scale(1.15)"
        fill="var(--art-sun)"
        {...INK}
        strokeWidth="1.3"
      />
    </Tile>
  );
}

export function GlyphCoordinator(p: GlyphProps) {
  return (
    <Tile tone="aqua" {...p}>
      <rect x="20" y="9" width="16" height="11" rx="3.5" fill="var(--art-paper)" {...INK} />
      <path
        d={STAR}
        transform="translate(28 14.5) scale(0.62)"
        fill="var(--art-sun)"
        {...INK}
        strokeWidth="1.6"
      />
      <path d="M28 20v6M15 26h26M15 26v6M28 26v6M41 26v6" {...INK} />
      <circle cx="15" cy="37" r="5" fill="var(--art-water-light)" {...INK} />
      <circle cx="28" cy="37" r="5" fill="var(--art-leaf)" {...INK} />
      <circle cx="41" cy="37" r="5" fill="var(--art-sun)" {...INK} />
      <path
        d="m26 37 1.5 1.5 3-3"
        stroke="var(--art-paper)"
        strokeWidth="1.6"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </Tile>
  );
}

export function GlyphScout(p: GlyphProps) {
  return (
    <Tile tone="sky" {...p}>
      <rect x="9" y="12" width="26" height="24" rx="3.5" fill="var(--art-land)" {...INK} />
      <path
        d="M9 30c4-2 7-1 10 0s7 1 9-1 5-1 7 0v2.5a3.5 3.5 0 0 1-3.5 3.5h-19A3.5 3.5 0 0 1 9 32.5Z"
        fill="var(--art-leaf)"
        opacity="0.7"
      />
      <MiniLake x={12} y={16} s={0.85} />
      <circle
        cx="34"
        cy="31"
        r="9"
        fill="var(--art-paper)"
        fillOpacity="0.55"
        {...INK}
        strokeWidth="2"
      />
      <path d="M40.5 37.5 47 44" {...INK} strokeWidth="3.6" />
      <path
        d="M30 28.5a4.5 4.5 0 0 1 4-2.5"
        stroke="var(--art-paper)"
        strokeWidth="1.6"
        strokeLinecap="round"
      />
      <rect x="29" y="31.5" width="10" height="4" rx="2" fill="var(--art-alert)" />
    </Tile>
  );
}

export function GlyphHistorian(p: GlyphProps) {
  return (
    <Tile tone="amber" {...p}>
      <path
        d="M8 16c7-2.5 13.5-1.5 20 2v25c-6.5-3.5-13-4.5-20-2Z"
        fill="var(--art-paper)"
        {...INK}
      />
      <path
        d="M48 16c-7-2.5-13.5-1.5-20 2v25c6.5-3.5 13-4.5 20-2Z"
        fill="var(--art-paper)"
        {...INK}
      />
      <path
        d="M12 23c3.5-.8 7-.4 11 .8M12 28c3.5-.8 7-.4 11 .8M12 33c3.5-.8 7-.4 11 .8"
        stroke="var(--art-ink)"
        strokeOpacity="0.35"
        strokeWidth="1.4"
        strokeLinecap="round"
      />
      <path
        d="m32 33 4-4.5 3 2.5 5-7"
        stroke="var(--art-water-deep)"
        strokeWidth="2.2"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      <circle cx="44" cy="24" r="1.8" fill="var(--art-alert)" />
      <path
        d="M32 37.5h12"
        stroke="var(--art-ink)"
        strokeOpacity="0.35"
        strokeWidth="1.4"
        strokeLinecap="round"
      />
    </Tile>
  );
}

export function GlyphAnalyst(p: GlyphProps) {
  return (
    <Tile tone="violet" {...p}>
      <rect x="11" y="9" width="24" height="34" rx="3" fill="var(--art-paper)" {...INK} />
      <path
        d="M15.5 15h15"
        stroke="var(--art-ink)"
        strokeOpacity="0.6"
        strokeWidth="1.8"
        strokeLinecap="round"
      />
      <path
        d="M16 31V25M20.5 31V21M25 31v-4.5M29.5 31V23"
        stroke="var(--art-water-deep)"
        strokeWidth="2.6"
        strokeLinecap="round"
      />
      <path
        d="m15.5 36.5 1.6 1.6 3-3M23 37.5h7"
        stroke="var(--art-leaf)"
        strokeWidth="1.7"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      <circle
        cx="37"
        cy="35"
        r="7"
        fill="var(--art-water-light)"
        fillOpacity="0.85"
        {...INK}
        strokeWidth="1.9"
      />
      <path d="M42 40 47 45" {...INK} strokeWidth="3.4" />
    </Tile>
  );
}

export function GlyphReporter(p: GlyphProps) {
  return (
    <Tile tone="green" {...p}>
      <path
        d="M12 12h30a3.5 3.5 0 0 1 3.5 3.5v16a3.5 3.5 0 0 1-3.5 3.5H25l-7 6.5V35h-6a3.5 3.5 0 0 1-3.5-3.5v-16A3.5 3.5 0 0 1 12 12Z"
        fill="var(--art-paper)"
        {...INK}
      />
      <path
        d="M15 19h20M15 24h24M15 29h14"
        stroke="var(--art-ink)"
        strokeOpacity="0.4"
        strokeWidth="1.6"
        strokeLinecap="round"
      />
      <circle cx="40" cy="38" r="7.5" fill="var(--art-leaf)" {...INK} />
      <path
        d="m36.5 38 2.5 2.5 4.5-5"
        stroke="var(--art-paper)"
        strokeWidth="2"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </Tile>
  );
}

/* --------------------------------------------------------------------------------------------- */
/* Outputs and features                                                                           */
/* --------------------------------------------------------------------------------------------- */

export function GlyphAnswer(p: GlyphProps) {
  const dots = [
    { x: 20, y: 22, c: "var(--risk-low)" },
    { x: 30, y: 22, c: "var(--risk-low)" },
    { x: 20, y: 32, c: "var(--risk-low)" },
    { x: 30, y: 32, c: "var(--art-water)" },
  ];
  return (
    <Tile tone="aqua" {...p}>
      <rect x="11" y="13" width="28" height="29" rx="5" fill="var(--art-paper)" {...INK} />
      {dots.map((d) => (
        <circle
          key={`${d.x}${d.y}`}
          cx={d.x}
          cy={d.y}
          r="3.6"
          fill={d.c}
          {...INK}
          strokeWidth="1.2"
        />
      ))}
      <path
        d="M15.5 38h19"
        stroke="var(--art-ink)"
        strokeOpacity="0.35"
        strokeWidth="1.5"
        strokeLinecap="round"
      />
      <circle cx="40" cy="38" r="7.5" fill="var(--art-leaf)" {...INK} />
      <path
        d="m36.5 38 2.5 2.5 4.5-5"
        stroke="var(--art-paper)"
        strokeWidth="2"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </Tile>
  );
}

export function GlyphFieldObservation(p: GlyphProps) {
  return (
    <Tile tone="aqua" {...p}>
      <rect x="13" y="12" width="30" height="34" rx="4" fill="var(--art-paper)" {...INK} />
      <rect x="21" y="9" width="14" height="6.5" rx="2" fill="var(--art-metal)" {...INK} />
      <path
        d="M28 18.5c-2.8 3.6-4.2 5.6-4.2 7.4a4.2 4.2 0 0 0 8.4 0c0-1.8-1.4-3.8-4.2-7.4Z"
        fill="var(--art-water)"
        {...INK}
      />
      <path
        d="m17.5 35.5 1.6 1.6 3-3M25 36.5h13M17.5 41.5l1.6 1.6 3-3M25 42.5h9"
        stroke="var(--art-ink)"
        strokeOpacity="0.55"
        strokeWidth="1.5"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </Tile>
  );
}

export function GlyphPdf(p: GlyphProps) {
  return (
    <Tile tone="rose" {...p}>
      <path
        d="M15 9h17.5l9.5 9.5V45a2.5 2.5 0 0 1-2.5 2.5h-24.5A2.5 2.5 0 0 1 12.5 45V11.5A2.5 2.5 0 0 1 15 9Z"
        fill="var(--art-paper)"
        {...INK}
      />
      <path d="M32.5 9v9.5H42" {...INK} />
      <path
        d="M17 16h11M17 20.5h15"
        stroke="var(--art-ink)"
        strokeOpacity="0.35"
        strokeWidth="1.5"
        strokeLinecap="round"
      />
      <path
        d="M18 30v-3M22 30v-6M26 30v-4M30 30v-7"
        stroke="var(--art-water-deep)"
        strokeWidth="2.2"
        strokeLinecap="round"
      />
      <rect
        x="9"
        y="33.5"
        width="22"
        height="9"
        rx="2.5"
        fill="var(--art-alert)"
        {...INK}
        strokeWidth="1.3"
      />
      <text
        x="20"
        y="40.4"
        textAnchor="middle"
        fontSize="6.5"
        fontWeight="700"
        fontFamily="var(--font-sans)"
        fill="#fff"
      >
        PDF
      </text>
    </Tile>
  );
}

export function GlyphTrace(p: GlyphProps) {
  const rows = [
    { y: 14, c: "var(--art-water)", w: 18 },
    { y: 28, c: "var(--art-panel)", w: 22 },
    { y: 42, c: "var(--art-leaf)", w: 14 },
  ];
  return (
    <Tile tone="violet" {...p}>
      <path
        d="M17 14v28"
        stroke="var(--art-ink)"
        strokeOpacity="0.35"
        strokeWidth="2"
        strokeDasharray="2 3"
        strokeLinecap="round"
      />
      {rows.map((r) => (
        <g key={r.y}>
          <circle cx="17" cy={r.y} r="4.2" fill={r.c} {...INK} />
          <rect
            x="24"
            y={r.y - 3.5}
            width={r.w}
            height="7"
            rx="3.5"
            fill="var(--art-paper)"
            {...INK}
            strokeWidth="1.3"
          />
          <path
            d={`M27.5 ${r.y}h${r.w - 8}`}
            stroke="var(--art-ink)"
            strokeOpacity="0.35"
            strokeWidth="1.4"
            strokeLinecap="round"
          />
        </g>
      ))}
    </Tile>
  );
}

export function GlyphSelfCheck(p: GlyphProps) {
  return (
    <Tile tone="green" {...p}>
      <path
        d="M28 8.5 43 14v11.5C43 35.5 36.5 42.5 28 47c-8.5-4.5-15-11.5-15-21.5V14Z"
        fill="var(--art-paper)"
        {...INK}
      />
      <path
        d="M16.5 32c3-2 6-2 9 0s6 2 9 0 5.5-1.5 7 0"
        stroke="var(--art-water)"
        strokeWidth="2.2"
        strokeLinecap="round"
      />
      <path
        d="M19 37.5c2.5-1.6 5-1.6 7.5 0s5 1.6 7.5 0 3.5-1 4.5-.2"
        stroke="var(--art-water-light)"
        strokeWidth="2"
        strokeLinecap="round"
      />
      <path
        d="m21 22.5 5 5 9.5-10"
        stroke="var(--art-leaf)"
        strokeWidth="3"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </Tile>
  );
}

export function GlyphLab(p: GlyphProps) {
  return (
    <Tile tone="green" {...p}>
      <path
        d="M22 9h12M24 9v12L13.5 40.5a3.6 3.6 0 0 0 3.2 5.5h22.6a3.6 3.6 0 0 0 3.2-5.5L32 21V9"
        fill="var(--art-paper)"
        {...INK}
      />
      <path d="M18 33h20l4.4 8a3 3 0 0 1-2.6 4.5H16.2a3 3 0 0 1-2.6-4.5Z" fill="var(--art-leaf)" />
      <path
        d="M22 9h12M24 9v12L13.5 40.5a3.6 3.6 0 0 0 3.2 5.5h22.6a3.6 3.6 0 0 0 3.2-5.5L32 21V9"
        {...INK}
      />
      <circle cx="24" cy="39" r="1.9" fill="var(--art-paper)" />
      <circle cx="30.5" cy="36" r="1.4" fill="var(--art-paper)" />
      <circle cx="28" cy="27" r="1.3" fill="var(--art-leaf)" />
      <path
        d="M44 13c-2.4 3-3.5 4.7-3.5 6.2a3.5 3.5 0 0 0 7 0c0-1.5-1.1-3.2-3.5-6.2Z"
        fill="var(--art-water)"
        {...INK}
        strokeWidth="1.3"
      />
    </Tile>
  );
}

export function GlyphCorrection(p: GlyphProps) {
  return (
    <Tile tone="sky" {...p}>
      <rect
        x="18"
        y="8"
        width="24"
        height="30"
        rx="3"
        fill="var(--art-paper)"
        opacity="0.7"
        {...INK}
      />
      <rect x="11" y="14" width="24" height="31" rx="3" fill="var(--art-paper)" {...INK} />
      <path
        d="M15.5 21h15M15.5 25.5h11"
        stroke="var(--art-ink)"
        strokeOpacity="0.35"
        strokeWidth="1.5"
        strokeLinecap="round"
      />
      <path d="M15.5 33h6" stroke="var(--art-alert)" strokeWidth="2" strokeLinecap="round" />
      <path d="M15.5 38h9" stroke="var(--art-leaf)" strokeWidth="2" strokeLinecap="round" />
      <circle cx="39" cy="38" r="8" fill="var(--art-water-light)" {...INK} />
      <path
        d="M35.2 37.5a4 4 0 0 1 7-2.3M42.8 38.5a4 4 0 0 1-7 2.3"
        stroke="var(--art-water-deep)"
        strokeWidth="1.9"
        strokeLinecap="round"
      />
      <path
        d="m42.4 32.6-.2 2.8-2.8-.3M35.6 43.4l.2-2.8 2.8.3"
        stroke="var(--art-water-deep)"
        strokeWidth="1.6"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </Tile>
  );
}

function NumberPin({ x, y, n, fill }: { x: number; y: number; n: number; fill: string }) {
  return (
    <g>
      <path
        d={`M${x} ${y + 9.5}c-3-3.8-4.6-6-4.6-8.2a4.6 4.6 0 0 1 9.2 0c0 2.2-1.6 4.4-4.6 8.2Z`}
        fill={fill}
        {...INK}
        strokeWidth="1.3"
      />
      <text
        x={x}
        y={y + 3.3}
        textAnchor="middle"
        fontSize="5.6"
        fontWeight="700"
        fontFamily="var(--font-sans)"
        fill="#fff"
      >
        {n}
      </text>
    </g>
  );
}

export function GlyphSampleFirst(p: GlyphProps) {
  return (
    <Tile tone="aqua" {...p}>
      <rect x="9" y="11" width="38" height="34" rx="5" fill="var(--art-paper)" {...INK} />
      <MiniLake x={12} y={18} s={0.8} />
      <MiniLake x={27} y={31} s={0.75} />
      <path
        d="M33 16c3-1 6 0 8 2"
        stroke="var(--art-water-light)"
        strokeWidth="2"
        strokeLinecap="round"
      />
      <NumberPin x={20} y={15} n={1} fill="var(--art-alert)" />
      <NumberPin x={37} y={22} n={2} fill="var(--art-sun)" />
      <NumberPin x={22} y={30} n={3} fill="var(--art-water-deep)" />
    </Tile>
  );
}

export function GlyphConfidence(p: GlyphProps) {
  return (
    <Tile tone="sky" {...p}>
      <circle
        cx="28"
        cy="28"
        r="15.5"
        stroke="var(--art-ink)"
        strokeOpacity="0.15"
        strokeWidth="3.4"
      />
      <path
        d="M28 12.5A15.5 15.5 0 1 1 12.5 28"
        stroke="var(--art-leaf)"
        strokeWidth="3.4"
        strokeLinecap="round"
      />
      <circle cx="28" cy="28" r="10.5" fill="var(--art-paper)" {...INK} />
      <path
        d="M19 29c2-1.5 4-1.5 6 0s4 1.5 6 0 3.8-1.2 5.5-.3"
        stroke="var(--art-water)"
        strokeWidth="2"
        strokeLinecap="round"
      />
      <path
        d="M21 33.5c1.7-1.2 3.4-1.2 5 0s3.4 1.2 5 0 2.6-.8 3.6-.3"
        stroke="var(--art-water-light)"
        strokeWidth="1.8"
        strokeLinecap="round"
      />
      <circle cx="28" cy="23" r="2.2" fill="var(--art-ink)" />
    </Tile>
  );
}

export function GlyphPicture(p: GlyphProps) {
  return (
    <Tile tone="aqua" {...p}>
      <rect x="9" y="12" width="38" height="32" rx="4" fill="var(--art-paper)" {...INK} />
      <rect x="13" y="16" width="30" height="21" rx="2" fill="var(--art-water-light)" />
      <path d="M13 30l7-7 6 5 5-4 12 9v2a2 2 0 0 1-2 2H15a2 2 0 0 1-2-2Z" fill="var(--art-land)" />
      <path
        d="M16 34c3-2 7-2.5 11-1s8 1 12-.5c2 .5 3 1.2 4 2V35a2 2 0 0 1-2 2H15a2 2 0 0 1-2-2Z"
        fill="var(--art-water)"
      />
      <circle cx="37" cy="21" r="2.6" fill="var(--art-sun)" />
      <rect x="13" y="16" width="30" height="21" rx="2" {...INK} strokeWidth="1.2" />
      <path
        d="M13 41h12"
        stroke="var(--art-ink)"
        strokeOpacity="0.4"
        strokeWidth="1.4"
        strokeLinecap="round"
      />
    </Tile>
  );
}

export function GlyphCalendar(p: GlyphProps) {
  const colors = [
    "var(--risk-low)",
    "var(--risk-low)",
    "var(--risk-medium)",
    "var(--risk-medium)",
    "var(--risk-low)",
    "var(--risk-high)",
    "var(--risk-high)",
    "var(--risk-medium)",
    "var(--risk-low)",
    "var(--risk-medium)",
    "var(--risk-high)",
    "var(--risk-low)",
  ];
  return (
    <Tile tone="amber" {...p}>
      <rect x="10" y="12" width="36" height="33" rx="4.5" fill="var(--art-paper)" {...INK} />
      <path
        d="M10 16.5a4.5 4.5 0 0 1 4.5-4.5h27a4.5 4.5 0 0 1 4.5 4.5V20H10Z"
        fill="var(--art-alert)"
      />
      <path d="M10 20h36" {...INK} />
      <path d="M19 9v6M37 9v6" {...INK} strokeWidth="2.4" />
      {colors.map((c, i) => (
        <rect
          key={i}
          x={13.5 + (i % 4) * 7.6}
          y={23.5 + Math.floor(i / 4) * 6.8}
          width="5.6"
          height="4.8"
          rx="1.4"
          fill={c}
        />
      ))}
    </Tile>
  );
}

export function GlyphAlert(p: GlyphProps) {
  return (
    <Tile tone="rose" {...p}>
      <path
        d="M28 12c-6 0-10 4.5-10 10.5v7L14.5 35h27L38 29.5v-7C38 16.5 34 12 28 12Z"
        fill="var(--art-sun)"
        {...INK}
      />
      <path d="M24.5 38.5a3.5 3.5 0 0 0 7 0" fill="var(--art-paper)" {...INK} />
      <path
        d="M11 18.5a14 14 0 0 1 4-6M45 18.5a14 14 0 0 0-4-6"
        stroke="var(--art-alert)"
        strokeWidth="2"
        strokeLinecap="round"
      />
      <path
        d="M22.5 21a6 6 0 0 1 4-4"
        stroke="var(--art-paper)"
        strokeWidth="1.6"
        strokeLinecap="round"
        opacity="0.8"
      />
      <circle cx="39" cy="15" r="4.2" fill="var(--art-alert)" {...INK} strokeWidth="1.3" />
    </Tile>
  );
}

export function GlyphOpenData(p: GlyphProps) {
  return (
    <Tile tone="sky" {...p}>
      <path
        d="M12 15v20c0 2.5 5.4 4.5 12 4.5s12-2 12-4.5V15"
        fill="var(--art-water-light)"
        {...INK}
      />
      <ellipse cx="24" cy="15" rx="12" ry="4.5" fill="var(--art-paper)" {...INK} />
      <path
        d="M12 22c0 2.5 5.4 4.5 12 4.5s12-2 12-4.5M12 28.5c0 2.5 5.4 4.5 12 4.5s12-2 12-4.5"
        {...INK}
        strokeOpacity="0.7"
      />
      <circle cx="39" cy="38" r="8" fill="var(--art-leaf)" {...INK} />
      <path
        d="M39 33.5v8M35.8 38.5l3.2 3.2 3.2-3.2"
        stroke="var(--art-paper)"
        strokeWidth="2"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </Tile>
  );
}

export function GlyphFootprint(p: GlyphProps) {
  return (
    <Tile tone="green" {...p}>
      <path
        d="M13 42c0-15 9-26 30-29 1 20-9 30-24 30-2.5 0-4.5-.3-6-1Z"
        fill="var(--art-leaf)"
        {...INK}
      />
      <path
        d="M15 41c5-7 11-13.5 21-21"
        stroke="var(--art-paper)"
        strokeWidth="1.8"
        strokeLinecap="round"
        opacity="0.85"
      />
      <path
        d="M22 33.5h6M26 28h6"
        stroke="var(--art-paper)"
        strokeWidth="1.4"
        strokeLinecap="round"
        opacity="0.7"
      />
      <path
        d="m42 30-4 6.5h4l-3.5 6.5"
        stroke="var(--art-sun)"
        strokeWidth="2.2"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </Tile>
  );
}

/* --------------------------------------------------------------------------------------------- */
/* People and audiences                                                                           */
/* --------------------------------------------------------------------------------------------- */

export function GlyphApproval(p: GlyphProps) {
  return (
    <Tile tone="violet" {...p}>
      <circle cx="23" cy="20" r="7" fill="var(--art-land)" {...INK} />
      <path
        d="M20 17.5c1.5-1.5 4.5-1.5 6 .5"
        stroke="var(--art-ink)"
        strokeOpacity="0.4"
        strokeWidth="1.3"
        strokeLinecap="round"
      />
      <path
        d="M9.5 45c0-8.5 6-14.5 13.5-14.5S36.5 36.5 36.5 45Z"
        fill="var(--art-water-deep)"
        {...INK}
      />
      <circle cx="39.5" cy="35.5" r="8.5" fill="var(--art-leaf)" {...INK} />
      <path
        d="m35.5 35.5 3 3 5-5.5"
        stroke="var(--art-paper)"
        strokeWidth="2.2"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </Tile>
  );
}

export function GlyphUtility(p: GlyphProps) {
  return (
    <Tile tone="aqua" {...p}>
      <path d="M17 46 20.5 26h15L39 46M19 37h18" {...INK} />
      <path
        d="M15 17.5c0-4.5 5.8-7.5 13-7.5s13 3 13 7.5v5c0 3-5.8 5-13 5s-13-2-13-5Z"
        fill="var(--art-water)"
        {...INK}
      />
      <path d="M20 17h16" stroke="var(--art-water-light)" strokeWidth="2" strokeLinecap="round" />
      <path
        d="M28 31.5c-1.8 2.3-2.7 3.6-2.7 4.7a2.7 2.7 0 0 0 5.4 0c0-1.1-.9-2.4-2.7-4.7Z"
        fill="var(--art-water-light)"
        {...INK}
        strokeWidth="1.2"
      />
      <path d="M12 46h32" {...INK} />
    </Tile>
  );
}

export function GlyphReservoir(p: GlyphProps) {
  return (
    <Tile tone="sky" {...p}>
      <path d="M8 24h24v20H8Z" fill="var(--art-water)" />
      <path
        d="M8 30h22M8 36h22"
        stroke="var(--art-water-light)"
        strokeWidth="1.8"
        strokeLinecap="round"
      />
      <path d="M31 14h9l6 30H31Z" fill="var(--art-metal)" {...INK} />
      <path
        d="M34 20h5M34 26h6M34 32h7"
        stroke="var(--art-ink)"
        strokeOpacity="0.35"
        strokeWidth="1.4"
        strokeLinecap="round"
      />
      <path
        d="M46 44c2 0 3-2.5 5-2.5"
        stroke="var(--art-water)"
        strokeWidth="2.4"
        strokeLinecap="round"
      />
      <path d="M6 44h44" {...INK} />
      <circle cx="16" cy="15" r="3" fill="var(--art-sun)" />
    </Tile>
  );
}

export function GlyphAgency(p: GlyphProps) {
  return (
    <Tile tone="green" {...p}>
      <rect x="10" y="10" width="26" height="34" rx="3.5" fill="var(--art-paper)" {...INK} />
      <path
        d="M15 16h14"
        stroke="var(--art-ink)"
        strokeOpacity="0.5"
        strokeWidth="1.8"
        strokeLinecap="round"
      />
      <path
        d="M16 34v-6M21 34V22M26 34v-8M31 34v-4"
        stroke="var(--art-water-deep)"
        strokeWidth="2.6"
        strokeLinecap="round"
      />
      <circle cx="39" cy="38" r="9" fill="var(--art-water)" {...INK} />
      <path
        d="M30 38h18M39 29c-3.5 5-3.5 13 0 18M39 29c3.5 5 3.5 13 0 18"
        stroke="var(--art-water-light)"
        strokeWidth="1.4"
      />
      <circle cx="39" cy="38" r="9" {...INK} />
    </Tile>
  );
}
