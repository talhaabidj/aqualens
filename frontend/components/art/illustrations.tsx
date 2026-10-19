/**
 * AquaLens spot illustrations (onboarding, empty, error and offline states), in the glyphs' soft 3D
 * style: glossy objects with no outlines over a soft pool of coloured light and a floor shadow. The
 * paint comes from `ArtDefs` (components/art/glyphs.tsx), mounted once in the root layout.
 * 160 x 120. Decorative by default (aria-hidden); pass `label` when the drawing carries meaning.
 */
import type { ReactNode } from "react";

import { P } from "@/components/art/glyphs";
import { cn } from "@/lib/utils";

type ArtProps = { className?: string; label?: string };

function Frame({
  children,
  className,
  label,
  glow = ["#38bdf8", "#2dd4bf"],
}: ArtProps & { children: ReactNode; glow?: [string, string] }) {
  return (
    <svg
      viewBox="0 0 160 120"
      fill="none"
      overflow="visible"
      xmlns="http://www.w3.org/2000/svg"
      className={cn("h-auto w-40", className)}
      {...(label ? { role: "img", "aria-label": label } : { "aria-hidden": true })}
    >
      <ellipse
        cx="62"
        cy="58"
        rx="34"
        ry="28"
        fill={glow[0]}
        opacity="0.32"
        filter="url(#ax-glow)"
      />
      <ellipse
        cx="100"
        cy="64"
        rx="32"
        ry="26"
        fill={glow[1]}
        opacity="0.3"
        filter="url(#ax-glow)"
      />
      <ellipse
        cx="80"
        cy="104"
        rx="52"
        ry="6"
        fill="#0b1a4a"
        opacity="0.12"
        filter="url(#ax-blur)"
      />
      <g filter="url(#ax-drop-soft)">{children}</g>
    </svg>
  );
}

/** A glossy lake. */
function Lake({ x = 0, y = 0, s = 1 }: { x?: number; y?: number; s?: number }) {
  return (
    <g transform={`translate(${x} ${y}) scale(${s})`}>
      <path
        d="M4 22c4-12 21-17 37-14 14 2 22-3 33 1 12 5 13 18 3 25-9 6-25 4-36 8-15 5-33 3-38-6-2-4-1-10 1-14Z"
        fill={P.water}
      />
      <path
        d="M16 15c6-5 16-7 26-5"
        stroke="#fff"
        strokeOpacity="0.75"
        strokeWidth="3"
        strokeLinecap="round"
      />
      <path
        d="M30 32h14M54 29h9"
        stroke="#fff"
        strokeOpacity="0.45"
        strokeWidth="2.4"
        strokeLinecap="round"
      />
    </g>
  );
}

function Satellite({
  x,
  y,
  rotate = -28,
  s = 1,
}: {
  x: number;
  y: number;
  rotate?: number;
  s?: number;
}) {
  return (
    <g transform={`translate(${x} ${y}) rotate(${rotate}) scale(${s})`}>
      <rect x="-30" y="-8" width="20" height="16" rx="2.5" fill={P.deep} />
      <path
        d="M-23 -8v16M-16 -8v16M-30 0h20"
        stroke="#60a5fa"
        strokeOpacity="0.55"
        strokeWidth="1"
      />
      <rect x="10" y="-8" width="20" height="16" rx="2.5" fill={P.deep} />
      <path d="M17 -8v16M24 -8v16M10 0h20" stroke="#60a5fa" strokeOpacity="0.55" strokeWidth="1" />
      <rect x="-10" y="-1.5" width="20" height="3" rx="1.5" fill="#cbd5e1" />
      <rect x="-8" y="-11" width="16" height="22" rx="5" fill={P.metal} />
      <rect x="-5" y="-8" width="3.5" height="15" rx="1.75" fill="#fff" opacity="0.8" />
      <circle cx="0" cy="16" r="4.2" fill={P.gold} />
    </g>
  );
}

/* --------------------------------------------------------------------------------------------- */
/* Onboarding: the three steps                                                                    */
/* --------------------------------------------------------------------------------------------- */

/** Step 1: pick the water you look after. */
export function ArtPickWater(props: ArtProps) {
  return (
    <Frame {...props} glow={["#2dd4bf", "#38bdf8"]}>
      <path d="M30 44 62 32l38 12 32-12v58l-32 12-38-12-32 12Z" fill={P.white} />
      <path d="M62 32v58M100 44v58" stroke="#cbd5e1" strokeWidth="1.6" />
      <Lake x={38} y={58} s={0.95} />
      <g transform="translate(96 30)">
        <path d="M0 40C-10 28-15 21-15 13a15 15 0 0 1 30 0c0 8-5 15-15 27Z" fill={P.pin} />
        <circle cx="0" cy="13" r="6" fill="#fff" />
        <ellipse cx="-6" cy="4" rx="4" ry="2.4" fill="#fff" opacity="0.55" />
      </g>
    </Frame>
  );
}

/** Step 2: the satellite reads the water. */
export function ArtSatelliteReads(props: ArtProps) {
  return (
    <Frame {...props} glow={["#38bdf8", "#6366f1"]}>
      <path
        d="M102 44 72 82M112 48l-4 36"
        stroke="#fde68a"
        strokeWidth="3"
        strokeDasharray="4 6"
        strokeLinecap="round"
      />
      <Lake x={26} y={70} s={1.05} />
      <Satellite x={112} y={32} s={1.15} />
      <circle cx="40" cy="26" r="2" fill="#fde68a" />
      <circle cx="58" cy="16" r="1.5" fill="#fde68a" />
      <circle cx="140" cy="72" r="1.6" fill="#fde68a" />
    </Frame>
  );
}

/** Step 3: a clear answer, with how sure it is. */
export function ArtClearAnswer(props: ArtProps) {
  return (
    <Frame {...props} glow={["#4ade80", "#38bdf8"]}>
      <rect x="40" y="18" width="80" height="84" rx="16" fill={P.white} />
      <path d="M58 78a24 24 0 0 1 14-30" stroke="#4ade80" strokeWidth="9" strokeLinecap="round" />
      <path d="M76 46a24 24 0 0 1 10 0" stroke="#fbbf24" strokeWidth="9" strokeLinecap="round" />
      <path d="M90 48a24 24 0 0 1 12 30" stroke="#f43f5e" strokeWidth="9" strokeLinecap="round" />
      <path d="M80 78 68 60" stroke={P.ink} strokeWidth="5" strokeLinecap="round" />
      <circle cx="80" cy="78" r="6" fill={P.gold} />
      <rect x="64" y="88" width="32" height="6" rx="3" fill="#e2e8f0" />
      <circle cx="120" cy="24" r="14" fill="#fff" />
      <circle cx="120" cy="24" r="11" fill="#22c55e" />
      <path
        d="m114.5 24 4 4 7-7.5"
        stroke="#fff"
        strokeWidth="3.2"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </Frame>
  );
}

/* --------------------------------------------------------------------------------------------- */
/* Empty and problem states                                                                       */
/* --------------------------------------------------------------------------------------------- */

/** No water bodies yet. */
export function ArtNoWater(props: ArtProps) {
  return (
    <Frame {...props} glow={["#38bdf8", "#2dd4bf"]}>
      <path
        d="M32 64c5-14 27-20 47-17 18 3 27-4 42 1 14 6 16 22 4 31-11 8-31 6-45 10-19 6-41 4-47-7-2-6-2-12-1-18Z"
        fill="#38bdf8"
        fillOpacity="0.1"
        stroke="#7dd3fc"
        strokeWidth="2.4"
        strokeDasharray="6 7"
        strokeLinecap="round"
      />
      <circle cx="80" cy="68" r="18" fill={P.water} />
      <ellipse cx="73" cy="60" rx="6" ry="3.6" fill="#fff" opacity="0.6" />
      <path d="M80 59v18M71 68h18" stroke="#fff" strokeWidth="4.5" strokeLinecap="round" />
    </Frame>
  );
}

/** No assessments yet: the satellite is waiting. */
export function ArtNoAssessments(props: ArtProps) {
  return (
    <Frame {...props} glow={["#a78bfa", "#38bdf8"]}>
      <path
        d="M22 94c13-6 26-6 39 0s26 6 39 0 26-6 39 0"
        stroke={P.water}
        strokeWidth="5"
        strokeLinecap="round"
      />
      <path
        d="M38 106c11-5 21-5 32 0s21 5 32 0 21-5 32 0"
        stroke="#bae6fd"
        strokeWidth="4"
        strokeLinecap="round"
      />
      <Satellite x={80} y={52} rotate={0} s={1.25} />
      <text
        x="116"
        y="34"
        fill="#94a3b8"
        fontSize="12"
        fontWeight="700"
        fontFamily="var(--font-sans), system-ui"
      >
        z
      </text>
      <text
        x="126"
        y="22"
        fill="#94a3b8"
        fontSize="16"
        fontWeight="700"
        fontFamily="var(--font-sans), system-ui"
      >
        z
      </text>
    </Frame>
  );
}

/** Cloud covered the water every time the satellite passed. */
export function ArtCloudy(props: ArtProps) {
  return (
    <Frame {...props} glow={["#94a3b8", "#38bdf8"]}>
      <Lake x={24} y={60} s={1.15} />
      <path
        d="M46 70a16 16 0 0 1 4-31 22 22 0 0 1 42-6 17 17 0 0 1 24 15 14 14 0 0 1-3 28H54a11 11 0 0 1-8-6Z"
        fill={P.white}
      />
      <ellipse cx="66" cy="42" rx="12" ry="6" fill="#fff" />
      <path d="M96 92a11 11 0 0 1 3-21 15 15 0 0 1 29-3 11 11 0 0 1 6 21Z" fill="#e2e8f0" />
    </Frame>
  );
}

/** A page or record that does not exist: a buoy on open water. */
export function ArtNotFound(props: ArtProps) {
  return (
    <Frame {...props} glow={["#38bdf8", "#fb7185"]}>
      <path
        d="M18 88c13-6 26-6 39 0s26 6 39 0 26-6 39 0 10 3 10 3"
        stroke={P.water}
        strokeWidth="5"
        strokeLinecap="round"
      />
      <path
        d="M34 102c11-5 21-5 32 0s21 5 32 0 21-5 32 0"
        stroke="#bae6fd"
        strokeWidth="4"
        strokeLinecap="round"
      />
      <g transform="rotate(-8 80 60)">
        <path d="M80 22v14" stroke="#94a3b8" strokeWidth="3" strokeLinecap="round" />
        <circle cx="80" cy="20" r="5" fill={P.gold} />
        <path d="M64 84 69 42h22l5 42Z" fill={P.red} />
        <path d="M67.5 56h25M66.5 70h27" stroke="#fff" strokeWidth="6" />
        <path
          d="M72 46l-2 34"
          stroke="#fff"
          strokeOpacity="0.45"
          strokeWidth="3"
          strokeLinecap="round"
        />
        <rect x="58" y="82" width="44" height="7" rx="3.5" fill={P.ink} />
      </g>
    </Frame>
  );
}

/** Something went wrong: the signal to the satellite broke. */
export function ArtError(props: ArtProps) {
  return (
    <Frame {...props} glow={["#fb7185", "#fbbf24"]}>
      <Satellite x={114} y={34} />
      <path
        d="M98 50l-9 9 9 4-11 11"
        stroke="#f43f5e"
        strokeWidth="4.5"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      <rect x="36" y="76" width="44" height="24" rx="6" fill={P.white} />
      <path d="M58 76V58" stroke="#94a3b8" strokeWidth="3.4" strokeLinecap="round" />
      <path d="M46 58a12 12 0 0 1 24 0" stroke="#94a3b8" strokeWidth="3.4" strokeLinecap="round" />
      <circle cx="58" cy="88" r="4.4" fill="#f43f5e" />
    </Frame>
  );
}

/** No connection. */
export function ArtOffline(props: ArtProps) {
  return (
    <Frame {...props} glow={["#94a3b8", "#fb7185"]}>
      <path
        d="M44 84a17 17 0 0 1 4-33 25 25 0 0 1 48-6 19 19 0 0 1 24 18 15 15 0 0 1-4 27H52a10 10 0 0 1-8-6Z"
        fill={P.white}
      />
      <ellipse cx="68" cy="50" rx="12" ry="6" fill="#fff" />
      <path d="M56 32 104 98" stroke="#f43f5e" strokeWidth="6" strokeLinecap="round" />
    </Frame>
  );
}
