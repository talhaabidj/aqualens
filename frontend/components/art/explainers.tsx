/**
 * Small diagrams that explain one idea each, shown above the sentence in a term popover
 * (components/ui/term-info). Drawn with the theme's tokens so they read in light and dark, and
 * decorative: the popover's text says the same thing for screen readers.
 */
import type { ReactNode } from "react";

export type ExplainerKey =
  | "levels"
  | "who"
  | "algae"
  | "murky"
  | "plants"
  | "confidence"
  | "seenAgo"
  | "sampleFirst"
  | "changeChance"
  | "drinking"
  | "cannotSee";

const LOW = "var(--risk-low)";
const MED = "var(--risk-medium)";
const HIGH = "var(--risk-high)";
const WATER = "#38bdf8";
const INK = "currentColor";

function Frame({ children, label }: { children: ReactNode; label: string }) {
  return (
    <svg
      viewBox="0 0 240 72"
      className="h-auto w-full text-muted-foreground"
      role="img"
      aria-hidden
      data-explainer={label}
    >
      {children}
    </svg>
  );
}

function Text({
  x,
  y,
  children,
  anchor = "middle",
}: {
  x: number;
  y: number;
  children: ReactNode;
  anchor?: "start" | "middle" | "end";
}) {
  return (
    <text x={x} y={y} textAnchor={anchor} fontSize="9" fill={INK}>
      {children}
    </text>
  );
}

/** The 0–100 score as three bands, with where the WHO alert levels sit. */
function Levels() {
  return (
    <Frame label="levels">
      <rect x="10" y="22" width="73" height="14" rx="3" fill={LOW} />
      <rect x="85" y="22" width="72" height="14" rx="3" fill={MED} />
      <rect x="159" y="22" width="71" height="14" rx="3" fill={HIGH} />
      <Text x={46} y={16}>
        Low
      </Text>
      <Text x={121} y={16}>
        Medium
      </Text>
      <Text x={194} y={16}>
        High
      </Text>
      <Text x={10} y={50} anchor="start">
        0
      </Text>
      <Text x={84} y={50}>
        33
      </Text>
      <Text x={158} y={50}>
        66
      </Text>
      <Text x={230} y={50} anchor="end">
        100
      </Text>
      <Text x={121} y={64}>
        WHO alert level 1
      </Text>
      <Text x={194} y={64}>
        level 2
      </Text>
    </Frame>
  );
}

/** A thermometer of chlorophyll with the two WHO lines. */
function Who() {
  return (
    <Frame label="who">
      <rect
        x="20"
        y="30"
        width="200"
        height="12"
        rx="6"
        fill="none"
        stroke={INK}
        strokeOpacity="0.4"
      />
      <rect x="21" y="31" width="198" height="10" rx="5" fill="url(#ex-who)" />
      <defs>
        <linearGradient id="ex-who" x1="0" x2="1">
          <stop offset="0" stopColor={WATER} />
          <stop offset="0.5" stopColor="#4ade80" />
          <stop offset="1" stopColor="#15803d" />
        </linearGradient>
      </defs>
      <line x1="90" x2="90" y1="22" y2="50" stroke={MED} strokeWidth="2" />
      <line x1="160" x2="160" y1="22" y2="50" stroke={HIGH} strokeWidth="2" />
      <Text x={90} y={16}>
        12 µg/L · level 1
      </Text>
      <Text x={160} y={62}>
        24 µg/L · level 2
      </Text>
      <Text x={22} y={62} anchor="start">
        less algae
      </Text>
      <Text x={218} y={16} anchor="end">
        more
      </Text>
    </Frame>
  );
}

function Glass({ x, fill, label }: { x: number; fill: string; label: string }) {
  return (
    <g>
      <path d={`M${x} 14 h40 l-5 44 h-30 z`} fill="none" stroke={INK} strokeOpacity="0.5" />
      <path d={`M${x + 2} 24 h36 l-4 33 h-28 z`} fill={fill} />
      <Text x={x + 20} y={70}>
        {label}
      </Text>
    </g>
  );
}

/** Clear water next to algae-green water. */
function Algae() {
  return (
    <Frame label="algae">
      <Glass x={40} fill={WATER} label="clear" />
      <Glass x={100} fill="#86efac" label="some algae" />
      <Glass x={160} fill="#16a34a" label="a bloom" />
    </Frame>
  );
}

/** Clear water next to muddy water. */
function Murky() {
  return (
    <Frame label="murky">
      <Glass x={60} fill={WATER} label="clear" />
      <Glass x={140} fill="#a16207" label="murky" />
    </Frame>
  );
}

/** Floating plants on the water. */
function Plants() {
  return (
    <Frame label="plants">
      <rect x="10" y="30" width="220" height="30" rx="8" fill={WATER} fillOpacity="0.55" />
      {[40, 70, 150, 185, 205].map((x, i) => (
        <ellipse key={x} cx={x} cy={40 + (i % 2) * 8} rx="12" ry="6" fill="#16a34a" />
      ))}
      <Text x={120} y={18}>
        leaves and weed floating on the water
      </Text>
    </Frame>
  );
}

/** A lake with cloud over part of it: confidence is how much clear water was seen. */
function Confidence() {
  return (
    <Frame label="confidence">
      <ellipse cx="80" cy="40" rx="60" ry="22" fill={WATER} fillOpacity="0.6" />
      <ellipse cx="110" cy="34" rx="28" ry="12" fill="#e5e7eb" />
      <ellipse cx="96" cy="30" rx="16" ry="10" fill="#f3f4f6" />
      <Text x={196} y={30}>
        clear water
      </Text>
      <Text x={196} y={42}>
        seen → high
      </Text>
      <Text x={196} y={58}>
        hidden → lower
      </Text>
    </Frame>
  );
}

/** The satellite passes about every five days; cloud can hide a pass. */
function SeenAgo() {
  const days = [20, 64, 108, 152, 196];
  return (
    <Frame label="seenAgo">
      <line x1="10" x2="230" y1="44" y2="44" stroke={INK} strokeOpacity="0.4" />
      {days.map((x, i) => (
        <g key={x}>
          <circle
            cx={x}
            cy="44"
            r="5"
            fill={i === 2 ? "#e5e7eb" : WATER}
            stroke={INK}
            strokeOpacity="0.4"
          />
          <Text x={x} y={62}>
            {i === 4 ? "today" : `day ${i * 5}`}
          </Text>
        </g>
      ))}
      <Text x={108} y={30}>
        cloud
      </Text>
      <Text x={120} y={14}>
        a photo about every 5 days
      </Text>
    </Frame>
  );
}

/** A flask beside a ranked list: where a lab sample tells you most. */
function SampleFirst() {
  return (
    <Frame label="sampleFirst">
      <path
        d="M30 12 h16 v14 l14 30 a4 4 0 0 1 -4 6 h-36 a4 4 0 0 1 -4 -6 l14 -30 z"
        fill="none"
        stroke={INK}
        strokeOpacity="0.6"
      />
      <path d="M24 46 h28 l6 12 h-40 z" fill={WATER} />
      {["1  near a level boundary", "2  old photo", "3  drinking water"].map((t, i) => (
        <Text key={t} x={84} y={24 + i * 16} anchor="start">
          {t}
        </Text>
      ))}
    </Frame>
  );
}

/** What the satellite says, and the chance a lab would say another level. */
function ChangeChance() {
  // Illustrative, not data (Duo on MR 138): three levels, the satellite's reading marked, and a
  // separate "for example" line for the chance that a lab test lands elsewhere.
  const boxes: [number, string, string][] = [
    [10, "Low", LOW],
    [85, "Medium", MED],
    [160, "High", HIGH],
  ];
  return (
    <Frame label="changeChance">
      {boxes.map(([x, label, fill]) => (
        <g key={label}>
          <rect
            x={x}
            y="14"
            width="70"
            height="20"
            rx="5"
            fill={fill}
            fillOpacity={label === "Medium" ? 1 : 0.3}
          />
          <Text x={x + 35} y={28}>
            {label}
          </Text>
        </g>
      ))}
      <Text x={120} y={46}>
        the satellite says Medium
      </Text>
      <Text x={120} y={62}>
        for example, 4 in 10 lab tests would say Low or High
      </Text>
    </Frame>
  );
}

/** A reservoir feeding a tap. */
function Drinking() {
  return (
    <Frame label="drinking">
      <ellipse cx="60" cy="46" rx="44" ry="14" fill={WATER} fillOpacity="0.7" />
      <path d="M104 40 h60 v-14 h20" fill="none" stroke={INK} strokeOpacity="0.6" strokeWidth="3" />
      <path
        d="M184 22 h12 v10 h-6 v6"
        fill="none"
        stroke={INK}
        strokeOpacity="0.8"
        strokeWidth="3"
      />
      <circle cx="190" cy="48" r="3" fill={WATER} />
      <Text x={150} y={66}>
        sampled first; alerts stay on screen
      </Text>
    </Frame>
  );
}

/** Things only a water sample can find. */
function CannotSee() {
  const items = ["bacteria", "parasites", "toxins", "chemicals"];
  return (
    <Frame label="cannotSee">
      {items.map((t, i) => (
        <g key={t}>
          <circle cx={36 + i * 56} cy="30" r="14" fill="none" stroke={INK} strokeOpacity="0.5" />
          <line x1={26 + i * 56} y1="20" x2={46 + i * 56} y2="40" stroke={HIGH} strokeWidth="2" />
          <Text x={36 + i * 56} y={60}>
            {t}
          </Text>
        </g>
      ))}
    </Frame>
  );
}

const VISUALS: Record<ExplainerKey, () => ReactNode> = {
  levels: Levels,
  who: Who,
  algae: Algae,
  murky: Murky,
  plants: Plants,
  confidence: Confidence,
  seenAgo: SeenAgo,
  sampleFirst: SampleFirst,
  changeChance: ChangeChance,
  drinking: Drinking,
  cannotSee: CannotSee,
};

export function Explainer({ visual }: { visual: ExplainerKey }) {
  const Visual = VISUALS[visual];
  return (
    <div className="-mx-1 mb-2 rounded-md bg-surface-1 px-2 py-1.5">
      <Visual />
    </div>
  );
}
