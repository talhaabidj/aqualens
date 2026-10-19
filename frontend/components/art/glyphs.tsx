/**
 * AquaLens glyphs, soft 3D: a saturated gradient tile (like an app icon) holding lit, glossy
 * objects with no outlines. Shapes are shaded with shared material gradients and lifted off the
 * tile with a soft shadow; a sheen sits on every tile.
 *
 * The gradients and the shadow are defined once for the whole page (`ArtDefs`, mounted in the
 * root layout in a visible zero-size svg): a definition inside a hidden svg would not paint.
 * Every glyph is decorative by default (aria-hidden); pass `label` when it stands alone. Inside a
 * `group`, the objects lift slightly on hover.
 */
import type { ReactNode } from "react";

import { cn } from "@/lib/utils";

type Tone = "sky" | "teal" | "green" | "violet" | "rose" | "amber";
type GlyphProps = { className?: string; label?: string };

const TONES: Record<Tone, [string, string]> = {
  sky: ["#38bdf8", "#1d4ed8"],
  teal: ["#2dd4bf", "#0e7490"],
  green: ["#4ade80", "#047857"],
  violet: ["#a78bfa", "#4338ca"],
  rose: ["#fb7185", "#be123c"],
  amber: ["#fbbf24", "#c2410c"],
};

type Stops = [number, string, number?][];
const LINEAR: Record<string, { stops: Stops; x2?: number; y2?: number }> = {
  white: {
    stops: [
      [0, "#ffffff"],
      [1, "#dbe3ee"],
    ],
  },
  glass: {
    stops: [
      [0, "#ffffff", 0.96],
      [0.5, "#ffffff", 0.72],
      [1, "#ffffff", 0.9],
    ],
    x2: 1,
    y2: 0,
  },
  metal: {
    stops: [
      [0, "#ffffff"],
      [0.5, "#e2e8f0"],
      [1, "#94a3b8"],
    ],
    x2: 1,
    y2: 1,
  },
  water: {
    stops: [
      [0, "#67e8f9"],
      [1, "#0284c7"],
    ],
    x2: 1,
    y2: 1,
  },
  deep: {
    stops: [
      [0, "#1e3a8a"],
      [1, "#0b1a4a"],
    ],
  },
  gold: {
    stops: [
      [0, "#fde68a"],
      [0.55, "#fbbf24"],
      [1, "#d97706"],
    ],
    x2: 1,
    y2: 1,
  },
  leaf: {
    stops: [
      [0, "#bbf7d0"],
      [0.5, "#4ade80"],
      [1, "#15803d"],
    ],
    x2: 1,
    y2: 1,
  },
  liquid: {
    stops: [
      [0, "#a7f3d0"],
      [1, "#10b981"],
    ],
  },
  red: {
    stops: [
      [0, "#fda4af"],
      [0.5, "#f43f5e"],
      [1, "#be123c"],
    ],
    x2: 1,
    y2: 1,
  },
  land: {
    stops: [
      [0, "#fef3c7"],
      [1, "#e7c27d"],
    ],
  },
  ink: {
    stops: [
      [0, "#475569"],
      [1, "#0f172a"],
    ],
  },
};

/** The shared paint for every glyph and illustration. Mounted once, in the root layout. */
export function ArtDefs() {
  return (
    <svg width="0" height="0" aria-hidden className="pointer-events-none absolute">
      <defs>
        {Object.entries(TONES).map(([tone, [a, b]]) => (
          <linearGradient key={tone} id={`ax-t-${tone}`} x1="0" y1="0" x2="1" y2="1">
            <stop offset="0" stopColor={a} />
            <stop offset="1" stopColor={b} />
          </linearGradient>
        ))}
        {Object.entries(LINEAR).map(([name, { stops, x2 = 0, y2 = 1 }]) => (
          <linearGradient key={name} id={`ax-${name}`} x1="0" y1="0" x2={x2} y2={y2}>
            {stops.map(([o, c, op]) => (
              <stop key={o} offset={o} stopColor={c} stopOpacity={op ?? 1} />
            ))}
          </linearGradient>
        ))}
        <radialGradient id="ax-sheen" cx="0.28" cy="0.18" r="1">
          <stop offset="0" stopColor="#fff" stopOpacity="0.5" />
          <stop offset="0.55" stopColor="#fff" stopOpacity="0" />
        </radialGradient>
        <radialGradient id="ax-orb" cx="0.35" cy="0.3" r="0.85">
          <stop offset="0" stopColor="#fff" />
          <stop offset="0.6" stopColor="#e0e7ff" />
          <stop offset="1" stopColor="#a5b4fc" />
        </radialGradient>
        <radialGradient id="ax-pin" cx="0.35" cy="0.3" r="0.9">
          <stop offset="0" stopColor="#fda4af" />
          <stop offset="0.55" stopColor="#f43f5e" />
          <stop offset="1" stopColor="#9f1239" />
        </radialGradient>
        <radialGradient id="ax-star" cx="0.5" cy="0.4" r="0.7">
          <stop offset="0" stopColor="#fffbeb" />
          <stop offset="0.6" stopColor="#fcd34d" />
          <stop offset="1" stopColor="#f59e0b" />
        </radialGradient>
        <radialGradient id="ax-soft" cx="0.5" cy="0.45" r="0.6">
          <stop offset="0" stopColor="#fff" stopOpacity="0.95" />
          <stop offset="1" stopColor="#fff" stopOpacity="0.55" />
        </radialGradient>
        <filter
          id="ax-drop"
          x="-30%"
          y="-30%"
          width="160%"
          height="170%"
          colorInterpolationFilters="sRGB"
        >
          <feDropShadow dx="0" dy="4" stdDeviation="4" floodColor="#0b1a4a" floodOpacity="0.32" />
        </filter>
        <filter
          id="ax-drop-soft"
          x="-30%"
          y="-30%"
          width="160%"
          height="170%"
          colorInterpolationFilters="sRGB"
        >
          <feDropShadow dx="0" dy="6" stdDeviation="7" floodColor="#0b1a4a" floodOpacity="0.18" />
        </filter>
        <filter id="ax-blur" x="-50%" y="-50%" width="200%" height="200%">
          <feGaussianBlur stdDeviation="6" />
        </filter>
        <filter id="ax-glow" x="-100%" y="-100%" width="300%" height="300%">
          <feGaussianBlur stdDeviation="16" />
        </filter>
      </defs>
    </svg>
  );
}

/** Paint names for fills: `P.white` is `url(#ax-white)`. */
export const P = {
  white: "url(#ax-white)",
  glass: "url(#ax-glass)",
  metal: "url(#ax-metal)",
  water: "url(#ax-water)",
  deep: "url(#ax-deep)",
  gold: "url(#ax-gold)",
  leaf: "url(#ax-leaf)",
  liquid: "url(#ax-liquid)",
  red: "url(#ax-red)",
  land: "url(#ax-land)",
  ink: "url(#ax-ink)",
  orb: "url(#ax-orb)",
  pin: "url(#ax-pin)",
  star: "url(#ax-star)",
  soft: "url(#ax-soft)",
} as const;

function Tile({
  tone,
  className,
  label,
  children,
}: GlyphProps & { tone: Tone; children: ReactNode }) {
  return (
    <svg
      viewBox="0 0 120 120"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      className={cn("size-14 shrink-0", className)}
      {...(label ? { role: "img", "aria-label": label } : { "aria-hidden": true })}
    >
      <rect x="4" y="4" width="112" height="112" rx="28" fill={`url(#ax-t-${tone})`} />
      <rect x="4" y="4" width="112" height="112" rx="28" fill="url(#ax-sheen)" />
      <rect
        x="4.75"
        y="4.75"
        width="110.5"
        height="110.5"
        rx="27.25"
        stroke="#fff"
        strokeOpacity="0.22"
        strokeWidth="1.5"
      />
      <g
        filter="url(#ax-drop)"
        className="transition-transform duration-300 ease-[var(--ease-spring)] group-hover:-translate-y-1 group-hover:scale-[1.03] motion-reduce:transition-none"
        style={{ transformBox: "fill-box", transformOrigin: "center" }}
      >
        {children}
      </g>
    </svg>
  );
}

/** A glossy highlight on the upper-left of a round shape. */
function Glint({ x, y, r, o = 0.8 }: { x: number; y: number; r: number; o?: number }) {
  return (
    <ellipse
      cx={x - r * 0.35}
      cy={y - r * 0.4}
      rx={r * 0.38}
      ry={r * 0.24}
      fill="#fff"
      opacity={o}
    />
  );
}

/** A lake: glossy water with a light rim on its upper edge. */
function Lake({ x, y, s = 1 }: { x: number; y: number; s?: number }) {
  return (
    <g transform={`translate(${x} ${y}) scale(${s})`}>
      <path
        d="M2 14c3-8 13-11 22-9 7 1.5 12-2 18 1 6 2.7 6 11-1 14-6 2.5-14 1.2-20 3.4C12 26.4 3 24.4 2 19.4c-.4-2-.2-4 0-5.4Z"
        fill={P.water}
      />
      <path
        d="M9 10c4-3 10-4 15-3"
        stroke="#fff"
        strokeOpacity="0.75"
        strokeWidth="2"
        strokeLinecap="round"
      />
    </g>
  );
}

/** A round badge with a check mark, for "done" and "approved". */
function CheckBadge({
  x,
  y,
  r = 12,
  fill = "#22c55e",
}: {
  x: number;
  y: number;
  r?: number;
  fill?: string;
}) {
  return (
    <g>
      <circle cx={x} cy={y} r={r + 3} fill="#fff" />
      <circle cx={x} cy={y} r={r} fill={fill} />
      <path
        d={`M${x - r * 0.45} ${y}l${r * 0.32} ${r * 0.32} ${r * 0.6}-${r * 0.62}`}
        stroke="#fff"
        strokeWidth={r * 0.26}
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </g>
  );
}

/** A white card with a soft bottom shade. */
function Card({ x, y, w, h, r = 8 }: { x: number; y: number; w: number; h: number; r?: number }) {
  return <rect x={x} y={y} width={w} height={h} rx={r} fill={P.white} />;
}

/* ============================================================================================= */
/* The engine: the water, the image, the indices, the score                                       */
/* ============================================================================================= */

export function GlyphWaterMap(p: GlyphProps) {
  return (
    <Tile tone="teal" {...p}>
      <path d="M22 38 45 30l30 8 23-8v52l-23 8-30-8-23 8Z" fill={P.white} />
      <path d="M45 30v52M75 38v52" stroke="#cbd5e1" strokeWidth="1.5" />
      <Lake x={28} y={52} />
      <path d="M70 70c-8-10-12-15.5-12-21a12 12 0 0 1 24 0c0 5.5-4 11-12 21Z" fill={P.pin} />
      <circle cx="70" cy="49" r="4.6" fill="#fff" />
      <ellipse cx="65" cy="42" rx="3.2" ry="2" fill="#fff" opacity="0.55" />
    </Tile>
  );
}

export function GlyphSatelliteImage(p: GlyphProps) {
  return (
    <Tile tone="sky" {...p}>
      <circle cx="90" cy="28" r="1.6" fill="#fff" opacity="0.8" />
      <circle cx="24" cy="88" r="1.2" fill="#fff" opacity="0.6" />
      <circle cx="98" cy="80" r="1" fill="#fff" opacity="0.7" />
      <g transform="rotate(-32 60 60)">
        <rect x="18" y="49" width="27" height="22" rx="3" fill={P.deep} />
        <path
          d="M27 49v22M36 49v22M18 60h27"
          stroke="#60a5fa"
          strokeOpacity="0.55"
          strokeWidth="1.2"
        />
        <rect x="75" y="49" width="27" height="22" rx="3" fill={P.deep} />
        <path
          d="M84 49v22M93 49v22M75 60h27"
          stroke="#60a5fa"
          strokeOpacity="0.55"
          strokeWidth="1.2"
        />
        <rect x="45" y="58" width="30" height="4" rx="2" fill="#cbd5e1" />
        <rect x="49" y="44" width="22" height="32" rx="7" fill={P.metal} />
        <rect x="53" y="48" width="5" height="22" rx="2.5" fill="#fff" opacity="0.8" />
        <circle cx="60" cy="84" r="6" fill={P.gold} />
        <ellipse cx="58" cy="82" rx="2.2" ry="1.4" fill="#fff" opacity="0.8" />
      </g>
    </Tile>
  );
}

export function GlyphSpectralBands(p: GlyphProps) {
  const bars: [number, number, string][] = [
    [68, 22, "#38bdf8"],
    [75, 34, "#22d3ee"],
    [82, 18, "#4ade80"],
    [89, 42, "#facc15"],
    [96, 28, "#fb923c"],
    [103, 14, "#f43f5e"],
  ];
  return (
    <Tile tone="violet" {...p}>
      <path d="M14 66 34 60" stroke="#fef9c3" strokeWidth="5" strokeLinecap="round" />
      <path d="M26 88 44 32l18 56Z" fill={P.glass} />
      <path d="M38 44 33 78" stroke="#fff" strokeWidth="3" strokeLinecap="round" opacity="0.9" />
      {bars.map(([x, h, c]) => (
        <rect key={x} x={x} y={88 - h} width="5" height={h} rx="2.5" fill={c} />
      ))}
      <rect x="64" y="88" width="46" height="3" rx="1.5" fill="#fff" opacity="0.85" />
    </Tile>
  );
}

export function GlyphGauge(p: GlyphProps) {
  return (
    <Tile tone="sky" {...p}>
      <circle cx="60" cy="66" r="38" fill={P.white} />
      <path d="M34 72a27 27 0 0 1 10-22" stroke="#4ade80" strokeWidth="9" strokeLinecap="round" />
      <path d="M50 44a27 27 0 0 1 20 0" stroke="#fbbf24" strokeWidth="9" strokeLinecap="round" />
      <path d="M76 50a27 27 0 0 1 10 22" stroke="#f43f5e" strokeWidth="9" strokeLinecap="round" />
      <path d="M60 68 47 52" stroke={P.ink} strokeWidth="5" strokeLinecap="round" />
      <circle cx="60" cy="68" r="6.5" fill={P.gold} />
      <Glint x={60} y={68} r={6.5} />
      <rect x="47" y="84" width="26" height="8" rx="4" fill="#e2e8f0" />
    </Tile>
  );
}

/* ============================================================================================= */
/* The agents                                                                                     */
/* ============================================================================================= */

const STAR = "M0 -16c1.5 9 6.5 14 16 16-9.5 2-14.5 7-16 16-1.5-9-6.5-14-16-16 9.5-2 14.5-7 16-16Z";

export function GlyphAgents(p: GlyphProps) {
  const nodes: [number, number][] = [
    [60, 30],
    [88, 50],
    [78, 86],
    [42, 86],
    [32, 50],
  ];
  return (
    <Tile tone="violet" {...p}>
      <g stroke="#e0e7ff" strokeOpacity="0.6" strokeWidth="2.6" strokeLinecap="round">
        {nodes.map(([x, y]) => (
          <path key={`${x}${y}`} d={`M60 60 ${x} ${y}`} />
        ))}
      </g>
      {nodes.map(([x, y]) => (
        <g key={`n${x}${y}`}>
          <circle cx={x} cy={y} r="9" fill={P.orb} />
          <Glint x={x} y={y} r={9} o={0.9} />
        </g>
      ))}
      <path d={STAR} transform="translate(60 60)" fill={P.star} />
    </Tile>
  );
}

export function GlyphCoordinator(p: GlyphProps) {
  return (
    <Tile tone="teal" {...p}>
      <Card x={40} y={20} w={40} h={26} r={9} />
      <path d={STAR} transform="translate(60 33) scale(0.55)" fill={P.star} />
      <path
        d="M60 46v10M32 56h56M32 56v10M60 56v10M88 56v10"
        stroke="#fff"
        strokeWidth="4"
        strokeLinecap="round"
        strokeLinejoin="round"
        opacity="0.9"
      />
      {[32, 60, 88].map((x, i) => (
        <g key={x}>
          <circle cx={x} cy="80" r="12" fill={P.white} />
          <circle cx={x} cy="80" r="6" fill={["#38bdf8", "#22c55e", "#fbbf24"][i]} />
          <Glint x={x} y={80} r={12} o={0.7} />
        </g>
      ))}
    </Tile>
  );
}

export function GlyphScout(p: GlyphProps) {
  return (
    <Tile tone="sky" {...p}>
      <Card x={18} y={24} w={58} h={52} r={10} />
      <path d="M18 62h58v4a10 10 0 0 1-10 10H28a10 10 0 0 1-10-10Z" fill="#86efac" />
      <Lake x={24} y={32} s={0.9} />
      <circle cx="74" cy="70" r="20" fill={P.glass} />
      <circle cx="74" cy="70" r="20" stroke={P.metal} strokeWidth="6" />
      <path d="M88 84 102 98" stroke={P.ink} strokeWidth="9" strokeLinecap="round" />
      <ellipse
        cx="66"
        cy="62"
        rx="7"
        ry="4"
        fill="#fff"
        opacity="0.8"
        transform="rotate(-30 66 62)"
      />
    </Tile>
  );
}

export function GlyphHistorian(p: GlyphProps) {
  return (
    <Tile tone="amber" {...p}>
      <path d="M16 34c14-5 28-3 44 4v52c-16-7-30-9-44-4Z" fill={P.white} />
      <path d="M104 34c-14-5-28-3-44 4v52c16-7 30-9 44-4Z" fill={P.white} />
      <path d="M60 38v52" stroke="#cbd5e1" strokeWidth="2" />
      <path
        d="M24 48c8-2 16-1 28 2M24 58c8-2 16-1 28 2M24 68c8-2 16-1 28 2"
        stroke="#cbd5e1"
        strokeWidth="3"
        strokeLinecap="round"
      />
      <path
        d="m68 72 9-11 7 6 12-15"
        stroke="#f97316"
        strokeWidth="4.5"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      <circle cx="96" cy="52" r="4.5" fill="#f43f5e" />
    </Tile>
  );
}

export function GlyphAnalyst(p: GlyphProps) {
  const bars: [number, number, string][] = [
    [33, 26, "#818cf8"],
    [43, 38, "#6366f1"],
    [53, 20, "#a78bfa"],
    [63, 32, "#4f46e5"],
  ];
  return (
    <Tile tone="violet" {...p}>
      <Card x={22} y={18} w={54} h={76} r={9} />
      <rect x="31" y="28" width="30" height="5" rx="2.5" fill="#cbd5e1" />
      {bars.map(([x, h, c]) => (
        <rect key={x} x={x} y={78 - h} width="6" height={h} rx="3" fill={c} />
      ))}
      <circle cx="80" cy="76" r="15" fill={P.glass} />
      <circle cx="80" cy="76" r="15" stroke={P.metal} strokeWidth="5" />
      <path d="M91 87 102 98" stroke={P.ink} strokeWidth="8" strokeLinecap="round" />
      <ellipse
        cx="74"
        cy="70"
        rx="5"
        ry="3"
        fill="#fff"
        opacity="0.8"
        transform="rotate(-30 74 70)"
      />
    </Tile>
  );
}

export function GlyphReporter(p: GlyphProps) {
  return (
    <Tile tone="green" {...p}>
      <path
        d="M26 24h62a10 10 0 0 1 10 10v32a10 10 0 0 1-10 10H54L38 90V76H26a10 10 0 0 1-10-10V34a10 10 0 0 1 10-10Z"
        fill={P.white}
      />
      <rect x="28" y="38" width="44" height="5" rx="2.5" fill="#cbd5e1" />
      <rect x="28" y="50" width="54" height="5" rx="2.5" fill="#cbd5e1" />
      <rect x="28" y="62" width="30" height="5" rx="2.5" fill="#cbd5e1" />
      <CheckBadge x={88} y={82} r={12} />
    </Tile>
  );
}

/* ============================================================================================= */
/* Outputs and features                                                                           */
/* ============================================================================================= */

export function GlyphAnswer(p: GlyphProps) {
  const dots: [number, number, string][] = [
    [42, 46, "#22c55e"],
    [64, 46, "#22c55e"],
    [42, 68, "#22c55e"],
    [64, 68, "#0ea5e9"],
  ];
  return (
    <Tile tone="teal" {...p}>
      <Card x={24} y={26} w={60} h={62} r={12} />
      {dots.map(([x, y, c]) => (
        <g key={`${x}${y}`}>
          <circle cx={x} cy={y} r="8" fill={c} />
          <Glint x={x} y={y} r={8} o={0.6} />
        </g>
      ))}
      <CheckBadge x={86} y={84} r={12} />
    </Tile>
  );
}

export function GlyphFieldObservation(p: GlyphProps) {
  return (
    <Tile tone="sky" {...p}>
      <Card x={28} y={24} w={64} h={78} r={10} />
      <rect x="44" y="16" width="32" height="15" rx="5" fill={P.metal} />
      <path
        d="M60 38c-6.5 8.4-9.8 13-9.8 17.2a9.8 9.8 0 0 0 19.6 0c0-4.2-3.3-8.8-9.8-17.2Z"
        fill={P.water}
      />
      <ellipse cx="56" cy="52" rx="2.6" ry="4" fill="#fff" opacity="0.7" />
      {[74, 86].map((y) => (
        <g key={y}>
          <path
            d={`m38 ${y} 3.5 3.5 6.5-7`}
            stroke="#22c55e"
            strokeWidth="3.4"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
          <rect x="54" y={y - 2} width="28" height="5" rx="2.5" fill="#cbd5e1" />
        </g>
      ))}
    </Tile>
  );
}

export function GlyphPdf(p: GlyphProps) {
  return (
    <Tile tone="rose" {...p}>
      <path
        d="M34 16h36l20 20v62a6 6 0 0 1-6 6H34a6 6 0 0 1-6-6V22a6 6 0 0 1 6-6Z"
        fill={P.white}
      />
      <path d="M70 16v14a6 6 0 0 0 6 6h14Z" fill="#cbd5e1" />
      <rect x="38" y="32" width="24" height="5" rx="2.5" fill="#cbd5e1" />
      <rect x="38" y="43" width="34" height="5" rx="2.5" fill="#cbd5e1" />
      <rect x="20" y="62" width="50" height="22" rx="7" fill={P.red} />
      <text
        x="45"
        y="78.5"
        textAnchor="middle"
        fontSize="15"
        fontWeight="800"
        fontFamily="var(--font-sans), system-ui"
        fill="#fff"
        letterSpacing="0.5"
      >
        PDF
      </text>
      <rect x="76" y="70" width="5" height="18" rx="2.5" fill="#fb7185" />
      <rect x="84" y="62" width="5" height="26" rx="2.5" fill="#f43f5e" />
    </Tile>
  );
}

export function GlyphTrace(p: GlyphProps) {
  const rows: [number, string, number][] = [
    [32, "#38bdf8", 44],
    [60, "#a78bfa", 54],
    [88, "#22c55e", 36],
  ];
  return (
    <Tile tone="violet" {...p}>
      <path
        d="M34 32v56"
        stroke="#fff"
        strokeOpacity="0.55"
        strokeWidth="4"
        strokeDasharray="2 6"
        strokeLinecap="round"
      />
      {rows.map(([y, c, w]) => (
        <g key={y}>
          <circle cx="34" cy={y} r="9" fill={P.white} />
          <circle cx="34" cy={y} r="5" fill={c} />
          <rect x="50" y={y - 8} width={w} height="16" rx="8" fill={P.white} />
          <rect x="57" y={y - 2} width={w - 18} height="4" rx="2" fill="#cbd5e1" />
        </g>
      ))}
    </Tile>
  );
}

export function GlyphSelfCheck(p: GlyphProps) {
  return (
    <Tile tone="green" {...p}>
      <path d="M60 16 92 28v24c0 22-13.5 37-32 46-18.5-9-32-24-32-46V28Z" fill={P.white} />
      <path d="M60 16v82c-18.5-9-32-24-32-46V28Z" fill="#fff" opacity="0.5" />
      <path
        d="M38 70c6-4 12-4 18 0s12 4 18 0 9-3 12-1"
        stroke="#38bdf8"
        strokeWidth="4.5"
        strokeLinecap="round"
      />
      <path
        d="m44 46 11 11 21-22"
        stroke="#16a34a"
        strokeWidth="7"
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
        d="M50 22h20v4h-3v20l18 32a7 7 0 0 1-6 10.5H41A7 7 0 0 1 35 78l18-32V26h-3Z"
        fill={P.glass}
      />
      <path d="M42.5 65h35l7.4 13.2A5 5 0 0 1 80.6 86H39.4a5 5 0 0 1-4.3-7.8Z" fill={P.liquid} />
      <path
        d="M44 65c5-2 10 2 16 0s11-2 16 0"
        stroke="#ecfdf5"
        strokeWidth="2"
        strokeLinecap="round"
        opacity="0.9"
      />
      <circle cx="54" cy="76" r="3" fill="#fff" opacity="0.8" />
      <circle cx="64" cy="71" r="2" fill="#fff" opacity="0.7" />
      <circle cx="69" cy="79" r="1.6" fill="#fff" opacity="0.7" />
      <path d="M57 28v19L42 74" stroke="#fff" strokeWidth="3" strokeLinecap="round" opacity="0.9" />
    </Tile>
  );
}

export function GlyphCorrection(p: GlyphProps) {
  return (
    <Tile tone="sky" {...p}>
      <rect x="40" y="16" width="50" height="62" rx="9" fill="#fff" opacity="0.55" />
      <Card x={26} y={28} w={50} h={66} r={9} />
      <rect x="35" y="40" width="28" height="5" rx="2.5" fill="#cbd5e1" />
      <rect x="35" y="51" width="22" height="5" rx="2.5" fill="#cbd5e1" />
      <rect x="35" y="64" width="14" height="5" rx="2.5" fill="#f43f5e" />
      <rect x="35" y="75" width="20" height="5" rx="2.5" fill="#22c55e" />
      <circle cx="84" cy="80" r="17" fill={P.white} />
      <path
        d="M75 79a9.5 9.5 0 0 1 16.4-6.4M93 81a9.5 9.5 0 0 1-16.4 6.4"
        stroke="#0ea5e9"
        strokeWidth="4"
        strokeLinecap="round"
      />
      <path
        d="m92 67.5-.4 6-6-.4M76 92.5l.4-6 6 .4"
        stroke="#0ea5e9"
        strokeWidth="3.4"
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
        d={`M${x} ${y + 20}c-6.5-8-9.8-12.5-9.8-17a9.8 9.8 0 0 1 19.6 0c0 4.5-3.3 9-9.8 17Z`}
        fill={fill}
      />
      <text
        x={x}
        y={y + 7.4}
        textAnchor="middle"
        fontSize="11"
        fontWeight="800"
        fontFamily="var(--font-sans), system-ui"
        fill="#fff"
      >
        {n}
      </text>
    </g>
  );
}

export function GlyphSampleFirst(p: GlyphProps) {
  return (
    <Tile tone="teal" {...p}>
      <Card x={16} y={22} w={88} h={76} r={14} />
      <Lake x={22} y={40} s={0.8} />
      <Lake x={58} y={66} s={0.75} />
      <NumberPin x={42} y={28} n={1} fill={P.red} />
      <NumberPin x={82} y={40} n={2} fill={P.gold} />
      <NumberPin x={50} y={60} n={3} fill="#0ea5e9" />
    </Tile>
  );
}

export function GlyphConfidence(p: GlyphProps) {
  return (
    <Tile tone="sky" {...p}>
      <circle cx="60" cy="60" r="36" fill={P.white} />
      <circle cx="60" cy="60" r="28" stroke="#e2e8f0" strokeWidth="8" />
      <path d="M60 32a28 28 0 1 1-28 28" stroke="#22c55e" strokeWidth="8" strokeLinecap="round" />
      <circle cx="60" cy="60" r="17" fill={P.water} />
      <path
        d="M46 62c4-3 8-3 12 0s8 3 12 0 6-2 6.5-1.5"
        stroke="#fff"
        strokeWidth="2.6"
        strokeLinecap="round"
        opacity="0.9"
      />
      <Glint x={60} y={60} r={17} o={0.7} />
    </Tile>
  );
}

export function GlyphPicture(p: GlyphProps) {
  return (
    <Tile tone="teal" {...p}>
      <Card x={16} y={24} w={88} h={72} r={12} />
      <rect x="24" y="32" width="72" height="48" rx="6" fill="#bae6fd" />
      <path d="M24 66l16-16 14 12 12-9 30 22v2a6 6 0 0 1-6 6H30a6 6 0 0 1-6-6Z" fill={P.land} />
      <path
        d="M30 74c7-5 16-6 25-2.5s18 2.5 27-1.5c5 1 9 3 14 6v2a6 6 0 0 1-6 6H30a6 6 0 0 1-6-6Z"
        fill={P.water}
      />
      <circle cx="82" cy="44" r="6" fill={P.gold} />
      <rect x="24" y="86" width="30" height="4" rx="2" fill="#cbd5e1" />
    </Tile>
  );
}

export function GlyphCalendar(p: GlyphProps) {
  const colors = [
    "#22c55e",
    "#22c55e",
    "#fbbf24",
    "#fbbf24",
    "#22c55e",
    "#f43f5e",
    "#f43f5e",
    "#fbbf24",
    "#22c55e",
    "#fbbf24",
    "#f43f5e",
    "#22c55e",
  ];
  return (
    <Tile tone="amber" {...p}>
      <Card x={20} y={24} w={80} h={76} r={12} />
      <path d="M20 36a12 12 0 0 1 12-12h56a12 12 0 0 1 12 12v8H20Z" fill={P.red} />
      <rect x="38" y="14" width="7" height="18" rx="3.5" fill={P.metal} />
      <rect x="75" y="14" width="7" height="18" rx="3.5" fill={P.metal} />
      {colors.map((c, i) => (
        <rect
          key={i}
          x={29 + (i % 4) * 17}
          y={52 + Math.floor(i / 4) * 15}
          width="12"
          height="10"
          rx="3"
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
        d="M26 44a34 34 0 0 1 9-14M94 44a34 34 0 0 0-9-14"
        stroke="#fff"
        strokeOpacity="0.7"
        strokeWidth="4"
        strokeLinecap="round"
      />
      <path d="M60 26c-14 0-22 10-22 24v14l-7 11h58l-7-11V50c0-14-8-24-22-24Z" fill={P.gold} />
      <path
        d="M48 40c2-5 6-8 11-8.5"
        stroke="#fff"
        strokeWidth="3.5"
        strokeLinecap="round"
        opacity="0.85"
      />
      <path d="M51 80a9 9 0 0 0 18 0Z" fill="#fde68a" />
      <circle cx="82" cy="32" r="9" fill="#fff" />
      <circle cx="82" cy="32" r="5.5" fill="#e11d48" />
    </Tile>
  );
}

export function GlyphOpenData(p: GlyphProps) {
  return (
    <Tile tone="sky" {...p}>
      <path d="M22 30v44c0 6 12 10 28 10s28-4 28-10V30" fill={P.white} />
      <ellipse cx="50" cy="30" rx="28" ry="10" fill="#f8fafc" />
      <path
        d="M22 45c0 6 12 10 28 10s28-4 28-10M22 60c0 6 12 10 28 10s28-4 28-10"
        stroke="#cbd5e1"
        strokeWidth="2.4"
      />
      <ellipse cx="44" cy="28" rx="10" ry="3" fill="#fff" />
      <circle cx="84" cy="82" r="18" fill="#fff" />
      <circle cx="84" cy="82" r="14" fill="#22c55e" />
      <path
        d="M84 74v15M77 83l7 7 7-7"
        stroke="#fff"
        strokeWidth="4"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </Tile>
  );
}

export function GlyphFootprint(p: GlyphProps) {
  return (
    <Tile tone="green" {...p}>
      <path d="M24 94c0-34 20-58 70-66 2 46-20 68-54 68-6 0-11-.6-16-2Z" fill={P.leaf} />
      <path d="M28 92c12-16 26-31 50-50" stroke="#dcfce7" strokeWidth="3.4" strokeLinecap="round" />
      <path
        d="M44 76h14M54 62h14"
        stroke="#dcfce7"
        strokeWidth="2.6"
        strokeLinecap="round"
        opacity="0.8"
      />
      <path
        d="m96 54-10 16h10l-8 16"
        stroke="#fde047"
        strokeWidth="5"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </Tile>
  );
}

/* ============================================================================================= */
/* People and audiences                                                                           */
/* ============================================================================================= */

export function GlyphApproval(p: GlyphProps) {
  return (
    <Tile tone="violet" {...p}>
      <circle cx="50" cy="42" r="15" fill="#fde7c9" />
      <path d="M36 40c2-10 12-15 21-11 4 1.8 6.5 5 7.5 9-8-4-19-2.5-28.5 2Z" fill="#7c2d12" />
      <Glint x={50} y={42} r={15} o={0.5} />
      <path d="M22 98c0-19 12.5-32 28-32s28 13 28 32Z" fill={P.white} />
      <CheckBadge x={84} y={78} r={14} />
    </Tile>
  );
}

export function GlyphUtility(p: GlyphProps) {
  return (
    <Tile tone="teal" {...p}>
      <path
        d="M40 100 46 58h28l6 42M43 84h34"
        stroke="#fff"
        strokeWidth="5"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      <path d="M30 36c0-10 13-16 30-16s30 6 30 16v12c0 7-13 12-30 12s-30-5-30-12Z" fill={P.water} />
      <ellipse cx="60" cy="36" rx="30" ry="10" fill="#a5f3fc" />
      <ellipse cx="50" cy="34" rx="10" ry="3" fill="#fff" opacity="0.8" />
      <rect x="20" y="98" width="80" height="5" rx="2.5" fill="#fff" opacity="0.85" />
    </Tile>
  );
}

export function GlyphReservoir(p: GlyphProps) {
  return (
    <Tile tone="sky" {...p}>
      <circle cx="34" cy="32" r="8" fill={P.gold} />
      <path d="M14 56h54v40H14Z" fill={P.water} />
      <path
        d="M18 66h44M18 78h44"
        stroke="#fff"
        strokeOpacity="0.55"
        strokeWidth="3"
        strokeLinecap="round"
      />
      <path d="M66 32h18l14 64H66Z" fill={P.white} />
      <path
        d="M72 44h10M72 58h14M72 72h18"
        stroke="#cbd5e1"
        strokeWidth="3"
        strokeLinecap="round"
      />
      <path d="M98 96c4 0 6-5 10-5" stroke="#67e8f9" strokeWidth="5" strokeLinecap="round" />
      <rect x="10" y="94" width="96" height="5" rx="2.5" fill="#fff" opacity="0.85" />
    </Tile>
  );
}

export function GlyphAgency(p: GlyphProps) {
  const bars: [number, number, string][] = [
    [30, 16, "#38bdf8"],
    [40, 30, "#0ea5e9"],
    [50, 22, "#22c55e"],
    [60, 12, "#16a34a"],
  ];
  return (
    <Tile tone="green" {...p}>
      <Card x={18} y={18} w={56} h={74} r={9} />
      <rect x="28" y="28" width="30" height="5" rx="2.5" fill="#cbd5e1" />
      {bars.map(([x, h, c]) => (
        <rect key={x} x={x} y={76 - h} width="6" height={h} rx="3" fill={c} />
      ))}
      <circle cx="82" cy="80" r="20" fill={P.water} />
      <path
        d="M62 80h40M82 60c-8 11-8 29 0 40M82 60c8 11 8 29 0 40"
        stroke="#e0f2fe"
        strokeWidth="2.6"
        fill="none"
      />
      <Glint x={82} y={80} r={20} o={0.6} />
    </Tile>
  );
}

/* ============================================================================================= */
/* Everyday uses of the water                                                                     */
/* ============================================================================================= */

function Waves({ y, o = 1 }: { y: number; o?: number }) {
  return (
    <path
      d={`M16 ${y}c7-5 14-5 21 0s14 5 21 0 14-5 21 0 14 5 21 0 7-3 10-2`}
      stroke="#fff"
      strokeOpacity={o}
      strokeWidth="6"
      strokeLinecap="round"
    />
  );
}

export function GlyphSwim(p: GlyphProps) {
  return (
    <Tile tone="sky" {...p}>
      <circle cx="44" cy="44" r="11" fill={P.gold} />
      <Glint x={44} y={44} r={11} />
      <path d="M57 60c9-13 22-19 36-17" stroke="#fff" strokeWidth="8" strokeLinecap="round" />
      <Waves y={74} />
      <Waves y={90} o={0.55} />
    </Tile>
  );
}

export function GlyphPets(p: GlyphProps) {
  return (
    <Tile tone="amber" {...p}>
      <path d="M36 32c-11 2-17 17-15 34 2 11 8 15 15 11l4-30Z" fill="#7c2d12" />
      <path d="M84 32c11 2 17 17 15 34-2 11-8 15-15 11l-4-30Z" fill="#7c2d12" />
      <path
        d="M36 48c0-15 11-24 24-24s24 9 24 24v18c0 17-11 30-24 30S36 83 36 66Z"
        fill="#fde7c9"
      />
      <ellipse cx="60" cy="74" rx="15" ry="13" fill="#fff" />
      <circle cx="49" cy="55" r="4" fill="#1e293b" />
      <circle cx="71" cy="55" r="4" fill="#1e293b" />
      <circle cx="50.5" cy="53.5" r="1.3" fill="#fff" />
      <circle cx="72.5" cy="53.5" r="1.3" fill="#fff" />
      <path d="M54 68h12l-6 6Z" fill="#1e293b" />
      <path
        d="M60 74v4c-3 3-7 3-10 0M60 78c3 3 7 3 10 0"
        stroke="#1e293b"
        strokeWidth="2.6"
        strokeLinecap="round"
        fill="none"
      />
      <path d="M46 98c4-2 24-2 28 0" stroke="#f43f5e" strokeWidth="6" strokeLinecap="round" />
    </Tile>
  );
}

export function GlyphFish(p: GlyphProps) {
  return (
    <Tile tone="teal" {...p}>
      <circle cx="24" cy="32" r="3" fill="#fff" opacity="0.7" />
      <circle cx="32" cy="24" r="2" fill="#fff" opacity="0.6" />
      <path d="M18 60c13-20 36-27 58-17l22-14v62L76 77c-22 10-45 3-58-17Z" fill={P.white} />
      <path d="M58 44c5 10 5 22 0 32" stroke="#7dd3fc" strokeWidth="4" strokeLinecap="round" />
      <path d="M76 43 98 29v24Z" fill="#7dd3fc" opacity="0.6" />
      <circle cx="38" cy="55" r="5" fill="#0f172a" />
      <circle cx="39.5" cy="53.5" r="1.6" fill="#fff" />
      <path
        d="M28 50c6-8 14-11 22-11"
        stroke="#fff"
        strokeWidth="2.5"
        strokeLinecap="round"
        opacity="0.9"
      />
    </Tile>
  );
}

export function GlyphDrink(p: GlyphProps) {
  return (
    <Tile tone="sky" {...p}>
      <path d="M32 24h48l-6 64a8 8 0 0 1-8 7.2H46a8 8 0 0 1-8-7.2Z" fill={P.glass} />
      <path d="M36.6 52h38.8l-3.6 36a6 6 0 0 1-6 5.4H46.2a6 6 0 0 1-6-5.4Z" fill={P.water} />
      <path
        d="M38 52c6-2 12 2 19 0s13-2 19 0"
        stroke="#e0f2fe"
        strokeWidth="2"
        strokeLinecap="round"
      />
      <path d="M42 30l4 52" stroke="#fff" strokeWidth="3.5" strokeLinecap="round" opacity="0.9" />
      <path d="M92 18c-6 7.8-9 12-9 16a9 9 0 0 0 18 0c0-4-3-8.2-9-16Z" fill={P.water} />
      <ellipse cx="88" cy="32" rx="2.2" ry="3.6" fill="#fff" opacity="0.7" />
    </Tile>
  );
}

/* ============================================================================================= */
/* Around the image, places and settings                                                          */
/* ============================================================================================= */

export function GlyphRain(p: GlyphProps) {
  const drops: [number, number][] = [
    [38, 78],
    [56, 84],
    [74, 78],
    [47, 96],
    [65, 100],
  ];
  return (
    <Tile tone="sky" {...p}>
      <path d="M32 66a17 17 0 0 1 5.4-33.2 23 23 0 0 1 44 5A15 15 0 0 1 84 66Z" fill={P.white} />
      <ellipse cx="44" cy="42" rx="9" ry="5" fill="#fff" />
      {drops.map(([x, y]) => (
        <g key={`${x}${y}`}>
          <path
            d={`M${x} ${y - 9}c-3.4 4.4-5.1 6.8-5.1 9a5.1 5.1 0 0 0 10.2 0c0-2.2-1.7-4.6-5.1-9Z`}
            fill="#bae6fd"
          />
          <ellipse cx={x - 1.5} cy={y - 1} rx="1.2" ry="2" fill="#fff" />
        </g>
      ))}
    </Tile>
  );
}

export function GlyphTemperature(p: GlyphProps) {
  return (
    <Tile tone="amber" {...p}>
      <rect x="42" y="16" width="22" height="58" rx="11" fill={P.white} />
      <rect x="49" y="28" width="8" height="46" rx="4" fill={P.red} />
      <circle cx="53" cy="80" r="15" fill={P.red} />
      <Glint x={53} y={80} r={15} />
      <path
        d="M70 30h10M70 42h7M70 54h10"
        stroke="#fff"
        strokeWidth="3.4"
        strokeLinecap="round"
        opacity="0.85"
      />
      <path
        d="M74 86c5-3.6 10-3.6 15 0s8 3.6 11 2"
        stroke="#7dd3fc"
        strokeWidth="5"
        strokeLinecap="round"
      />
      <path
        d="M74 98c5-3.6 10-3.6 15 0s8 3.6 11 2"
        stroke="#fff"
        strokeOpacity="0.7"
        strokeWidth="5"
        strokeLinecap="round"
      />
    </Tile>
  );
}

export function GlyphLandUse(p: GlyphProps) {
  return (
    <Tile tone="green" {...p}>
      <path d="M14 50 60 28l46 22-46 22Z" fill="#bbf7d0" />
      <path d="M14 50v20l46 22V72Z" fill="#e7c27d" />
      <path d="M106 50v20L60 92V72Z" fill="#c08a3e" />
      <path
        d="M30 46 60 32M38 50l30-14M46 54l30-14M54 58l30-14"
        stroke="#4ade80"
        strokeWidth="3"
        strokeLinecap="round"
      />
      <path
        d="M44 62c4-2 9-2 13 0s9 2 13 0"
        stroke="#38bdf8"
        strokeWidth="4"
        strokeLinecap="round"
      />
      <circle cx="84" cy="44" r="7" fill={P.leaf} />
      <circle cx="94" cy="50" r="5" fill={P.leaf} />
    </Tile>
  );
}

export function GlyphNearMe(p: GlyphProps) {
  return (
    <Tile tone="teal" {...p}>
      <circle
        cx="60"
        cy="60"
        r="40"
        stroke="#fff"
        strokeOpacity="0.35"
        strokeWidth="2.4"
        strokeDasharray="4 6"
      />
      <circle
        cx="60"
        cy="60"
        r="24"
        fill="#fff"
        fillOpacity="0.18"
        stroke="#fff"
        strokeOpacity="0.6"
        strokeWidth="2.4"
      />
      <Lake x={14} y={20} s={0.55} />
      <Lake x={76} y={78} s={0.5} />
      <circle cx="60" cy="60" r="11" fill="#fff" />
      <circle cx="60" cy="60" r="7" fill="#f43f5e" />
      <Glint x={60} y={60} r={7} o={0.7} />
    </Tile>
  );
}

export function GlyphHistory(p: GlyphProps) {
  return (
    <Tile tone="violet" {...p}>
      <rect x="44" y="16" width="56" height="42" rx="9" fill="#fff" opacity="0.45" />
      <rect x="32" y="28" width="56" height="42" rx="9" fill="#fff" opacity="0.7" />
      <rect x="20" y="40" width="56" height="42" rx="9" fill={P.land} />
      <Lake x={26} y={48} s={0.95} />
      <circle cx="84" cy="84" r="17" fill={P.white} />
      <path
        d="M84 75v10l6 4"
        stroke="#6366f1"
        strokeWidth="4"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </Tile>
  );
}

export function GlyphLakes(p: GlyphProps) {
  const cells: [number, number][] = [
    [18, 18],
    [62, 18],
    [18, 62],
    [62, 62],
  ];
  return (
    <Tile tone="teal" {...p}>
      {cells.map(([x, y]) => (
        <g key={`${x}${y}`}>
          <rect x={x} y={y} width="40" height="40" rx="9" fill={P.land} />
          <Lake x={x + 2} y={y + 6} s={0.78} />
        </g>
      ))}
    </Tile>
  );
}

export function GlyphTheme(p: GlyphProps) {
  return (
    <Tile tone="violet" {...p}>
      <circle cx="60" cy="60" r="34" fill={P.white} />
      <path d="M60 26a34 34 0 0 1 0 68Z" fill="#1e1b4b" />
      <circle cx="46" cy="52" r="8" fill={P.gold} />
      <path d="M73 46a10 10 0 1 0 9 14 8 8 0 0 1-9-14Z" fill="#fde68a" />
      <circle cx="80" cy="76" r="1.6" fill="#fff" />
      <circle cx="70" cy="84" r="1.2" fill="#fff" />
    </Tile>
  );
}

export function GlyphKey(p: GlyphProps) {
  return (
    <Tile tone="amber" {...p}>
      <circle cx="42" cy="44" r="21" fill={P.gold} />
      <circle cx="38" cy="40" r="7" fill="#c2410c" opacity="0.55" />
      <Glint x={42} y={44} r={21} o={0.7} />
      <path
        d="M57 59 96 98M80 82l9-9M88 90l7-7"
        stroke={P.gold}
        strokeWidth="10"
        strokeLinecap="round"
      />
      <path
        d="M60 61 92 93"
        stroke="#fff"
        strokeOpacity="0.5"
        strokeWidth="2.6"
        strokeLinecap="round"
      />
    </Tile>
  );
}

/** Lookup by the activity keys the API uses (CitizenActivity.key). */
export const ACTIVITY_GLYPH = {
  swim: GlyphSwim,
  pets: GlyphPets,
  fish: GlyphFish,
  drink: GlyphDrink,
} as const;
