/**
 * AquaLens illustrations: one flat style for onboarding, empty states and explanations.
 *
 * Every drawing uses the --art-* palette (globals.css), so it follows the light and dark themes,
 * and one outline colour (--art-ink, 2 px, round joins). Spot drawings are 160 x 120; badges
 * (activities, audiences, checks) are 64 x 64. Decorative by default (aria-hidden); pass `label`
 * when the drawing carries meaning on its own.
 */
import type { ReactNode, SVGProps } from "react";

import { cn } from "@/lib/utils";

type ArtProps = { className?: string; label?: string };

const INK = {
  stroke: "var(--art-ink)",
  strokeWidth: 2,
  strokeLinecap: "round",
  strokeLinejoin: "round",
} as const satisfies SVGProps<SVGPathElement>;

function Frame({
  children,
  className,
  label,
  size = "spot",
}: ArtProps & { children: ReactNode; size?: "spot" | "badge" }) {
  const box = size === "spot" ? "0 0 160 120" : "0 0 64 64";
  return (
    <svg
      viewBox={box}
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      className={cn(size === "spot" ? "h-auto w-40" : "size-16", className)}
      {...(label ? { role: "img", "aria-label": label } : { "aria-hidden": true })}
    >
      {children}
    </svg>
  );
}

/** A soft rounded backdrop shared by the spot drawings. */
function Backdrop() {
  return (
    <>
      <ellipse cx="80" cy="64" rx="70" ry="50" fill="var(--art-bg)" />
      <ellipse cx="112" cy="40" rx="26" ry="20" fill="var(--art-bg-2)" />
    </>
  );
}

/** An organic lake shape with a lighter shallow rim and two ripple lines. */
function Lake({ x = 0, y = 0, scale = 1 }: { x?: number; y?: number; scale?: number }) {
  return (
    <g transform={`translate(${x} ${y}) scale(${scale})`}>
      <path
        d="M14 22c4-11 21-16 37-13 14 2 22-3 33 1 12 5 13 18 3 25-9 6-25 4-36 8-15 5-33 3-38-6-2-4-1-10 1-15Z"
        fill="var(--art-water)"
        {...INK}
      />
      <path
        d="M24 21c5-6 16-8 27-6 10 2 18-1 25 2"
        stroke="var(--art-water-light)"
        strokeWidth="2.5"
        strokeLinecap="round"
      />
      <path
        d="M36 32h14M58 29h9"
        stroke="var(--art-water-light)"
        strokeWidth="2"
        strokeLinecap="round"
      />
    </g>
  );
}

function Satellite({ x = 0, y = 0, rotate = -20 }: { x?: number; y?: number; rotate?: number }) {
  return (
    <g transform={`translate(${x} ${y}) rotate(${rotate})`}>
      <rect x="-26" y="-6" width="16" height="12" rx="1.5" fill="var(--art-panel)" {...INK} />
      <rect x="10" y="-6" width="16" height="12" rx="1.5" fill="var(--art-panel)" {...INK} />
      <path d="M-18 -6v12M18 -6v12" stroke="var(--art-metal)" strokeWidth="1.2" />
      <path d="M-10 0h4M6 0h4" {...INK} />
      <rect x="-6" y="-8" width="12" height="16" rx="3" fill="var(--art-metal)" {...INK} />
      <circle cx="0" cy="11" r="2.5" fill="var(--art-sun)" {...INK} />
    </g>
  );
}

/* --------------------------------------------------------------------------------------------- */
/* Onboarding: the three steps                                                                    */
/* --------------------------------------------------------------------------------------------- */

/** Step 1: pick the water you look after. */
export function ArtPickWater(props: ArtProps) {
  return (
    <Frame {...props}>
      <Backdrop />
      <path
        d="M22 44h116M22 70h116M50 20v86M110 20v86"
        stroke="var(--art-ink)"
        strokeOpacity="0.12"
        strokeWidth="1.5"
      />
      <Lake x={26} y={56} scale={1.2} />
      <g transform="translate(80 26)">
        <path
          d="M0 34C-9 22-14 15-14 8a14 14 0 0 1 28 0c0 7-5 14-14 26Z"
          fill="var(--art-alert)"
          {...INK}
        />
        <circle cx="0" cy="8" r="5" fill="var(--art-paper)" {...INK} />
      </g>
      <ellipse cx="80" cy="62" rx="9" ry="2.5" fill="var(--art-ink)" opacity="0.18" />
    </Frame>
  );
}

/** Step 2: the satellite reads the water. */
export function ArtSatelliteReads(props: ArtProps) {
  return (
    <Frame {...props}>
      <Backdrop />
      <path
        d="M96 40 66 78M108 44l-6 38"
        stroke="var(--art-sun)"
        strokeWidth="2"
        strokeDasharray="3 5"
        strokeLinecap="round"
      />
      <Lake x={18} y={64} scale={1.25} />
      <Satellite x={110} y={32} />
      <circle cx="34" cy="28" r="2" fill="var(--art-sun)" />
      <circle cx="56" cy="16" r="1.5" fill="var(--art-sun)" />
      <circle cx="140" cy="70" r="1.5" fill="var(--art-sun)" />
    </Frame>
  );
}

/** Step 3: a clear answer, with how sure it is. */
export function ArtClearAnswer(props: ArtProps) {
  return (
    <Frame {...props}>
      <Backdrop />
      <rect x="38" y="20" width="84" height="84" rx="14" fill="var(--art-paper)" {...INK} />
      <path
        d="M56 78a24 24 0 0 1 16-30"
        stroke="var(--risk-low)"
        strokeWidth="7"
        strokeLinecap="round"
      />
      <path
        d="M76 47a24 24 0 0 1 12 1"
        stroke="var(--risk-medium)"
        strokeWidth="7"
        strokeLinecap="round"
      />
      <path
        d="M93 51a24 24 0 0 1 11 27"
        stroke="var(--risk-high)"
        strokeWidth="7"
        strokeLinecap="round"
      />
      <path d="M80 78 68 58" {...INK} strokeWidth="3" />
      <circle cx="80" cy="78" r="4" fill="var(--art-ink)" />
      <path
        d="M58 92h44"
        stroke="var(--art-ink)"
        strokeOpacity="0.25"
        strokeWidth="3"
        strokeLinecap="round"
      />
      <circle cx="122" cy="26" r="11" fill="var(--art-leaf)" {...INK} />
      <path d="m117 26 3.5 3.5 6.5-7" {...INK} stroke="var(--art-paper)" strokeWidth="2.5" />
    </Frame>
  );
}

/* --------------------------------------------------------------------------------------------- */
/* Empty and problem states                                                                       */
/* --------------------------------------------------------------------------------------------- */

/** No water bodies yet. */
export function ArtNoWater(props: ArtProps) {
  return (
    <Frame {...props}>
      <Backdrop />
      <path
        d="M30 62c5-13 25-19 44-16 17 3 26-4 40 1 14 6 16 21 4 30-11 7-30 5-43 9-18 6-40 4-46-7-2-5-1-11 1-17Z"
        fill="var(--art-paper)"
        stroke="var(--art-ink)"
        strokeWidth="2"
        strokeDasharray="5 6"
        strokeLinecap="round"
      />
      <circle cx="80" cy="66" r="14" fill="var(--art-water)" {...INK} />
      <path d="M80 59v14M73 66h14" {...INK} stroke="var(--art-paper)" strokeWidth="3" />
    </Frame>
  );
}

/** No assessments yet: the satellite is waiting. */
export function ArtNoAssessments(props: ArtProps) {
  return (
    <Frame {...props}>
      <Backdrop />
      <path
        d="M26 92c12-5 22-5 34 0s22 5 34 0 22-5 34 0"
        stroke="var(--art-water)"
        strokeWidth="3"
        strokeLinecap="round"
      />
      <path
        d="M40 104c10-4 18-4 28 0s18 4 28 0 18-4 28 0"
        stroke="var(--art-water-light)"
        strokeWidth="3"
        strokeLinecap="round"
      />
      <path
        d="M80 26a30 30 0 0 1 30 30"
        stroke="var(--art-ink)"
        strokeOpacity="0.2"
        strokeWidth="2"
        strokeDasharray="2 6"
        strokeLinecap="round"
      />
      <Satellite x={80} y={56} rotate={0} />
      <text
        x="114"
        y="40"
        fill="var(--art-ink)"
        fontSize="11"
        fontFamily="var(--font-sans)"
        opacity="0.5"
      >
        z
      </text>
      <text
        x="122"
        y="30"
        fill="var(--art-ink)"
        fontSize="14"
        fontFamily="var(--font-sans)"
        opacity="0.5"
      >
        z
      </text>
    </Frame>
  );
}

/** Cloud covered the water every time the satellite passed. */
export function ArtCloudy(props: ArtProps) {
  return (
    <Frame {...props}>
      <Backdrop />
      <Lake x={22} y={60} scale={1.2} />
      <path
        d="M44 64a14 14 0 0 1 4-27 20 20 0 0 1 38-6 15 15 0 0 1 22 13 12 12 0 0 1-2 24H50a10 10 0 0 1-6-4Z"
        fill="var(--art-paper)"
        {...INK}
      />
      <path
        d="M92 86a10 10 0 0 1 3-19 14 14 0 0 1 27-3 10 10 0 0 1 6 19Z"
        fill="var(--art-metal)"
        {...INK}
      />
    </Frame>
  );
}

/** A page or record that does not exist: a buoy on open water. */
export function ArtNotFound(props: ArtProps) {
  return (
    <Frame {...props}>
      <Backdrop />
      <path
        d="M20 86c12-6 24-6 36 0s24 6 36 0 24-6 36 0 12 3 12 3"
        stroke="var(--art-water)"
        strokeWidth="3"
        strokeLinecap="round"
      />
      <path
        d="M34 100c10-5 20-5 30 0s20 5 30 0 20-5 30 0"
        stroke="var(--art-water-light)"
        strokeWidth="3"
        strokeLinecap="round"
      />
      <g transform="rotate(-8 80 60)">
        <path d="M80 26v14" {...INK} />
        <circle cx="80" cy="24" r="4" fill="var(--art-sun)" {...INK} />
        <path d="M66 82 70 44h20l4 38Z" fill="var(--art-alert)" {...INK} />
        <path d="M68 58h24M67 70h26" stroke="var(--art-paper)" strokeWidth="5" />
        <path d="M60 82h40" {...INK} strokeWidth="3" />
      </g>
    </Frame>
  );
}

/** Something went wrong: the signal to the satellite broke. */
export function ArtError(props: ArtProps) {
  return (
    <Frame {...props}>
      <Backdrop />
      <Satellite x={112} y={34} />
      <path
        d="M96 52l-8 8 8 4-10 10"
        stroke="var(--art-alert)"
        strokeWidth="3"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      <path d="M30 96h56M40 96V78h36v18" fill="var(--art-paper)" {...INK} />
      <path d="M58 78V62" {...INK} />
      <path d="M48 62a10 10 0 0 1 20 0" {...INK} />
      <circle cx="58" cy="88" r="3" fill="var(--art-alert)" />
    </Frame>
  );
}

/** No connection. */
export function ArtOffline(props: ArtProps) {
  return (
    <Frame {...props}>
      <Backdrop />
      <path
        d="M46 82a16 16 0 0 1 4-31 24 24 0 0 1 46-6 18 18 0 0 1 22 17 14 14 0 0 1-4 26H54a10 10 0 0 1-8-6Z"
        fill="var(--art-paper)"
        {...INK}
      />
      <path d="M58 34 104 96" stroke="var(--art-alert)" strokeWidth="4" strokeLinecap="round" />
    </Frame>
  );
}

/* --------------------------------------------------------------------------------------------- */
/* Badges: what a reading means for everyday uses                                                 */
/* --------------------------------------------------------------------------------------------- */

function BadgeDisk({ tone = "var(--art-bg)" }: { tone?: string }) {
  return <circle cx="32" cy="32" r="30" fill={tone} />;
}

export function ArtSwim(props: ArtProps) {
  return (
    <Frame size="badge" {...props}>
      <BadgeDisk />
      <path
        d="M8 40c4-3 8-3 12 0s8 3 12 0 8-3 12 0 8 3 12 0"
        stroke="var(--art-water)"
        strokeWidth="3"
        strokeLinecap="round"
      />
      <path
        d="M12 49c4-3 8-3 12 0s8 3 12 0 8-3 12 0"
        stroke="var(--art-water-light)"
        strokeWidth="3"
        strokeLinecap="round"
      />
      <circle cx="26" cy="27" r="5" fill="var(--art-sun)" {...INK} />
      <path d="M32 33c4-6 10-9 18-8" {...INK} strokeWidth="3" />
    </Frame>
  );
}

export function ArtPets(props: ArtProps) {
  return (
    <Frame size="badge" {...props}>
      <BadgeDisk />
      <path d="M21 20c-5 1-8 8-7 16 1 5 4 7 7 5l2-14Z" fill="var(--art-water-deep)" {...INK} />
      <path d="M43 20c5 1 8 8 7 16-1 5-4 7-7 5l-2-14Z" fill="var(--art-water-deep)" {...INK} />
      <path
        d="M21 26c0-7 5-11 11-11s11 4 11 11v8c0 8-5 14-11 14s-11-6-11-14Z"
        fill="var(--art-land)"
        {...INK}
      />
      <ellipse cx="32" cy="38" rx="7" ry="6" fill="var(--art-paper)" />
      <circle cx="27" cy="29" r="1.8" fill="var(--art-ink)" />
      <circle cx="37" cy="29" r="1.8" fill="var(--art-ink)" />
      <path d="M29.5 35.5h5l-2.5 2.5Z" fill="var(--art-ink)" {...INK} strokeWidth="1.4" />
      <path
        d="M32 38v2.5c-1.5 1.6-3.5 1.6-5 0M32 40.5c1.5 1.6 3.5 1.6 5 0"
        {...INK}
        strokeWidth="1.6"
      />
      <path
        d="M26 50c2-1 10-1 12 0"
        stroke="var(--art-alert)"
        strokeWidth="3"
        strokeLinecap="round"
      />
    </Frame>
  );
}

export function ArtFish(props: ArtProps) {
  return (
    <Frame size="badge" {...props}>
      <BadgeDisk />
      <path
        d="M14 32c6-9 16-12 26-8l10-6v28l-10-6c-10 4-20 1-26-8Z"
        fill="var(--art-water)"
        {...INK}
      />
      <circle cx="22" cy="30" r="1.8" fill="var(--art-ink)" />
      <path
        d="M30 26c2 4 2 8 0 12"
        stroke="var(--art-water-light)"
        strokeWidth="2"
        strokeLinecap="round"
      />
    </Frame>
  );
}

export function ArtDrink(props: ArtProps) {
  return (
    <Frame size="badge" {...props}>
      <BadgeDisk />
      <path d="M20 18h24l-3 30a4 4 0 0 1-4 4H27a4 4 0 0 1-4-4Z" fill="var(--art-paper)" {...INK} />
      <path d="M22 30h20l-1.8 18a4 4 0 0 1-4 3.6h-8.4a4 4 0 0 1-4-3.6Z" fill="var(--art-water)" />
      <path d="M20 18h24l-3 30a4 4 0 0 1-4 4H27a4 4 0 0 1-4-4Z" {...INK} />
      <path
        d="M48 12c-3 4-4 6-4 8a4 4 0 0 0 8 0c0-2-1-4-4-8Z"
        fill="var(--art-water-deep)"
        {...INK}
        strokeWidth="1.6"
      />
    </Frame>
  );
}

/* --------------------------------------------------------------------------------------------- */
/* Badges: who it is for                                                                          */
/* --------------------------------------------------------------------------------------------- */

export function ArtUtility(props: ArtProps) {
  return (
    <Frame size="badge" {...props}>
      <BadgeDisk />
      <path d="M22 52 26 30h12l4 22M24 42h16" {...INK} />
      <path
        d="M20 22c0-5 5-8 12-8s12 3 12 8v4c0 3-5 5-12 5s-12-2-12-5Z"
        fill="var(--art-water)"
        {...INK}
      />
      <path d="M26 22h12" stroke="var(--art-water-light)" strokeWidth="2" strokeLinecap="round" />
      <path d="M16 52h32" {...INK} />
    </Frame>
  );
}

export function ArtReservoir(props: ArtProps) {
  return (
    <Frame size="badge" {...props}>
      <BadgeDisk />
      <path d="M8 28h26v22H8Z" fill="var(--art-water)" />
      <path
        d="M8 34h24M8 41h24"
        stroke="var(--art-water-light)"
        strokeWidth="2"
        strokeLinecap="round"
      />
      <path d="M32 18h10l6 32H32Z" fill="var(--art-metal)" {...INK} />
      <path
        d="M48 50c3 0 5-4 8-4"
        stroke="var(--art-water)"
        strokeWidth="3"
        strokeLinecap="round"
      />
      <path d="M6 50h52" {...INK} />
    </Frame>
  );
}

export function ArtAgency(props: ArtProps) {
  return (
    <Frame size="badge" {...props}>
      <BadgeDisk />
      <rect x="16" y="12" width="26" height="36" rx="3" fill="var(--art-paper)" {...INK} />
      <path
        d="M21 40V32M27 40V26M33 40V30"
        stroke="var(--art-water-deep)"
        strokeWidth="3"
        strokeLinecap="round"
      />
      <path
        d="M21 19h14"
        stroke="var(--art-ink)"
        strokeOpacity="0.35"
        strokeWidth="2"
        strokeLinecap="round"
      />
      <circle cx="44" cy="44" r="10" fill="var(--art-water)" {...INK} />
      <path
        d="M34 44h20M44 34c-4 6-4 14 0 20M44 34c4 6 4 14 0 20"
        stroke="var(--art-water-light)"
        strokeWidth="1.5"
      />
    </Frame>
  );
}

/* --------------------------------------------------------------------------------------------- */
/* Badges: how the science is checked                                                             */
/* --------------------------------------------------------------------------------------------- */

export function ArtScenes(props: ArtProps) {
  return (
    <Frame size="badge" {...props}>
      <BadgeDisk />
      <rect
        x="22"
        y="12"
        width="26"
        height="22"
        rx="3"
        fill="var(--art-land)"
        {...INK}
        transform="rotate(8 35 23)"
      />
      <rect
        x="16"
        y="20"
        width="28"
        height="24"
        rx="3"
        fill="var(--art-leaf)"
        {...INK}
        transform="rotate(-4 30 32)"
      />
      <rect x="14" y="28" width="30" height="24" rx="3" fill="var(--art-paper)" {...INK} />
      <path d="M18 44c4-6 10-8 15-6s7 0 9-3v13H18Z" fill="var(--art-water)" />
      <rect x="14" y="28" width="30" height="24" rx="3" {...INK} />
    </Frame>
  );
}

export function ArtPhysics(props: ArtProps) {
  return (
    <Frame size="badge" {...props}>
      <BadgeDisk />
      <path d="M10 22h14" stroke="var(--art-sun)" strokeWidth="3" strokeLinecap="round" />
      <path d="M32 14 46 40H18Z" fill="var(--art-water-light)" {...INK} />
      <path
        d="M42 30l12-6M43 34l12 0M42 38l12 6"
        strokeWidth="3"
        strokeLinecap="round"
        stroke="var(--art-water-deep)"
      />
      <path d="M42 38l12 6" strokeWidth="3" strokeLinecap="round" stroke="var(--art-alert)" />
      <path
        d="M12 52c5-3 9-3 14 0s9 3 14 0 9-3 14 0"
        stroke="var(--art-water)"
        strokeWidth="3"
        strokeLinecap="round"
      />
    </Frame>
  );
}

export function ArtLab(props: ArtProps) {
  return (
    <Frame size="badge" {...props}>
      <BadgeDisk />
      <path
        d="M26 12h12M28 12v14L16 48a4 4 0 0 0 3.5 6h25a4 4 0 0 0 3.5-6L36 26V12"
        fill="var(--art-paper)"
        {...INK}
      />
      <path
        d="M21 40h22l5.2 8.8A3.4 3.4 0 0 1 45.2 54H18.8a3.4 3.4 0 0 1-3-5.2Z"
        fill="var(--art-leaf)"
      />
      <path d="M26 12h12M28 12v14L16 48a4 4 0 0 0 3.5 6h25a4 4 0 0 0 3.5-6L36 26V12" {...INK} />
      <circle cx="28" cy="47" r="2" fill="var(--art-paper)" />
      <circle cx="35" cy="44" r="1.5" fill="var(--art-paper)" />
    </Frame>
  );
}

export function ArtApproves(props: ArtProps) {
  return (
    <Frame size="badge" {...props}>
      <BadgeDisk />
      <circle cx="26" cy="22" r="7" fill="var(--art-land)" {...INK} />
      <path d="M12 50c0-9 6-16 14-16s14 7 14 16Z" fill="var(--art-water-deep)" {...INK} />
      <circle cx="44" cy="40" r="11" fill="var(--art-leaf)" {...INK} />
      <path
        d="m39 40 3.5 3.5 6.5-7"
        stroke="var(--art-paper)"
        strokeWidth="2.5"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </Frame>
  );
}

/** Lookup by the activity keys the API uses (CitizenActivity.key). */
export const ACTIVITY_ART = {
  swim: ArtSwim,
  pets: ArtPets,
  fish: ArtFish,
  drink: ArtDrink,
} as const;
