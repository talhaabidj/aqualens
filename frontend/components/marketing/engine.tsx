import {
  BookOpenText,
  FileText,
  Gauge,
  ListTree,
  MapPin,
  Microscope,
  Network,
  Newspaper,
  Satellite,
  Share2,
  ShieldCheck,
  Sparkles,
  Waves,
  type LucideIcon,
} from "lucide-react";
import Link from "next/link";

import { FadeIn } from "@/components/motion/fade-in";
import { Stagger, StaggerItem } from "@/components/motion/stagger";
import { cn } from "@/lib/utils";

type Node = { icon: LucideIcon; title: string; note: string; tint: string };

/** The deterministic core: the same image always gives the same score. */
const CORE: Node[] = [
  {
    icon: MapPin,
    title: "The water",
    note: "outline traced from the map",
    tint: "text-aqua-600 dark:text-aqua-300",
  },
  {
    icon: Satellite,
    title: "Sentinel-2 image",
    note: "clearest recent scene",
    tint: "text-sky-600 dark:text-sky-300",
  },
  {
    icon: Waves,
    title: "Six spectral indices",
    note: "NDWI · MNDWI · NDTI · NDCI · NDVI · WRI",
    tint: "text-emerald-600 dark:text-emerald-300",
  },
  {
    icon: Gauge,
    title: "Risk score",
    note: "0–100, level and urgency",
    tint: "text-emerald-600 dark:text-emerald-300",
  },
];

/** The Gemini agent layer: explains the numbers, never changes them (colours as in the app's trace). */
const AGENTS: Node[] = [
  {
    icon: Network,
    title: "Coordinator",
    note: "plans the run",
    tint: "text-aqua-600 dark:text-aqua-300",
  },
  {
    icon: Satellite,
    title: "Scout",
    note: "confirms the scene, names the place",
    tint: "text-sky-600 dark:text-sky-300",
  },
  {
    icon: BookOpenText,
    title: "Historian",
    note: "trends, memory, local news",
    tint: "text-amber-600 dark:text-amber-300",
  },
  {
    icon: Microscope,
    title: "Analyst",
    note: "writes the brief, checks itself",
    tint: "text-violet-600 dark:text-violet-300",
  },
  {
    icon: Newspaper,
    title: "Reporter",
    note: "the plain-language summary",
    tint: "text-emerald-600 dark:text-emerald-300",
  },
];

const OUTPUTS = [
  { icon: ShieldCheck, label: "A clear answer for each use of the water" },
  { icon: FileText, label: "A PDF report" },
  { icon: ListTree, label: "Every agent step, on the record" },
  { icon: Share2, label: "Open data: STAC, CSV, GeoJSON" },
];

/** An animated dashed connector between two nodes (horizontal on wide screens, vertical on phones). */
function Flow({ className }: { className?: string }) {
  return (
    <span aria-hidden className={cn("flex shrink-0 items-center justify-center", className)}>
      <svg viewBox="0 0 40 8" className="hidden h-2 w-8 lg:block" fill="none">
        <line x1="0" y1="4" x2="40" y2="4" stroke="var(--border)" strokeWidth="2" />
        <line
          x1="0"
          y1="4"
          x2="40"
          y2="4"
          stroke="var(--aqua-500)"
          strokeWidth="2"
          strokeDasharray="4 6"
          className="animate-[dash-flow_1.2s_linear_infinite] motion-reduce:animate-none"
        />
      </svg>
      <svg viewBox="0 0 8 24" className="h-5 w-2 lg:hidden" fill="none">
        <line
          x1="4"
          y1="0"
          x2="4"
          y2="24"
          stroke="var(--aqua-500)"
          strokeWidth="2"
          strokeDasharray="4 6"
          className="animate-[dash-flow_1.2s_linear_infinite] motion-reduce:animate-none"
        />
      </svg>
    </span>
  );
}

function Lane({
  step,
  title,
  badge,
  nodes,
}: {
  step: string;
  title: string;
  badge: string;
  nodes: Node[];
}) {
  return (
    <div className="rounded-2xl border border-border bg-card p-5 sm:p-6">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="text-lg font-semibold tracking-tight">
          <span className="mr-2 text-primary tabular-nums">{step}</span>
          {title}
        </h3>
        <span className="rounded-full border border-border bg-secondary/60 px-2.5 py-1 text-xs font-medium">
          {badge}
        </span>
      </div>
      <Stagger className="mt-5 flex flex-col items-stretch lg:flex-row lg:items-center">
        {nodes.map((node, i) => (
          <StaggerItem
            key={node.title}
            className="flex flex-col items-stretch lg:flex-1 lg:flex-row lg:items-center"
          >
            <div className="flex flex-1 items-center gap-3 rounded-xl border border-border bg-background/60 px-3 py-3">
              <span className="grid size-9 shrink-0 place-items-center rounded-lg bg-secondary">
                <node.icon className={cn("size-4", node.tint)} aria-hidden />
              </span>
              <span className="min-w-0">
                <span className="block text-sm font-semibold">{node.title}</span>
                <span className="block text-xs text-muted-foreground">{node.note}</span>
              </span>
            </div>
            {i < nodes.length - 1 ? <Flow className="py-1 lg:px-1 lg:py-0" /> : null}
          </StaggerItem>
        ))}
      </Stagger>
    </div>
  );
}

/**
 * The original AquaLens engine, as it runs on every assessment: a deterministic core makes the
 * numbers, and five Gemini agents explain them without being able to change them.
 */
export function Engine() {
  return (
    <section aria-labelledby="engine-heading" className="border-t border-border bg-surface-1/50">
      <div className="container py-16 sm:py-24">
        <FadeIn>
          <p className="eyebrow">Inside every assessment</p>
          <h2
            id="engine-heading"
            className="mt-2 max-w-3xl text-3xl font-semibold tracking-tight text-balance sm:text-4xl"
          >
            Science makes the numbers. AI agents explain them.
          </h2>
          <p className="mt-3 max-w-2xl text-muted-foreground">
            A deterministic pipeline turns the satellite image into a score that is the same every
            time. Then five Gemini agents add context and write the explanation, and they cannot
            change the score.
          </p>
        </FadeIn>

        <div className="space-y-3 mt-10">
          <FadeIn>
            <Lane
              step="1"
              title="The numbers"
              badge="Deterministic · same image, same score"
              nodes={CORE}
            />
          </FadeIn>
          <FadeIn>
            <p className="flex items-center justify-center gap-2 py-1 text-xs text-muted-foreground">
              <Sparkles className="size-3.5 text-primary" aria-hidden />
              The score is handed to the agents read-only
            </p>
          </FadeIn>
          <FadeIn>
            <Lane
              step="2"
              title="The explanation"
              badge="Gemini · explains, never decides"
              nodes={AGENTS}
            />
          </FadeIn>
        </div>

        <FadeIn className="mt-6">
          <ul className="grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-4">
            {OUTPUTS.map(({ icon: Icon, label }) => (
              <li
                key={label}
                className="flex items-center gap-2 rounded-xl border border-border bg-card px-3 py-2.5 text-sm"
              >
                <Icon className="size-4 shrink-0 text-primary" aria-hidden />
                {label}
              </li>
            ))}
          </ul>
          <Link
            href="/methodology"
            className="mt-5 inline-flex text-sm font-medium text-primary underline-offset-4 hover:underline"
          >
            The full method: indices, scoring and every agent
          </Link>
        </FadeIn>
      </div>
    </section>
  );
}
