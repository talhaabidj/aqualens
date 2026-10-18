import {
  Activity,
  Bell,
  BookCheck,
  Bot,
  Calendar,
  ClipboardCheck,
  Database,
  FileText,
  FlaskConical,
  Gauge,
  History,
  Image as ImageIcon,
  Leaf,
  MapPin,
  ScanEye,
  ShieldCheck,
  type LucideIcon,
} from "lucide-react";

import { FadeIn } from "@/components/motion/fade-in";
import { Stagger, StaggerItem } from "@/components/motion/stagger";

type Feature = { icon: LucideIcon; title: string; text: string };

/** The product as it shipped in May 2026 (v1.0.0). */
const CORE: Feature[] = [
  {
    icon: MapPin,
    title: "Pick any water on a map",
    text: "Search, paste coordinates or tap; the shoreline is traced for you.",
  },
  {
    icon: Gauge,
    title: "A 0–100 risk score",
    text: "Six spectral indices from Sentinel-2, scored the same way every time.",
  },
  {
    icon: Bot,
    title: "Five Gemini agents",
    text: "Plan, add history and local news, write and check the explanation.",
  },
  {
    icon: ClipboardCheck,
    title: "Field observations",
    text: "What someone saw at the water re-scores the assessment.",
  },
  {
    icon: FileText,
    title: "PDF report",
    text: "The result, the reasoning and the agent trace, ready to send.",
  },
  {
    icon: Activity,
    title: "Every step on the record",
    text: "The agent trace shows what each agent did, and why.",
  },
];

/** Added in v1.1 (October 2026), built and released on GitLab. */
const ADDED: Feature[] = [
  {
    icon: ShieldCheck,
    title: "Science that checks itself",
    text: "20 real scenes re-scored by the live code, every change and every day.",
  },
  {
    icon: FlaskConical,
    title: "Checked against the lab",
    text: "772 lab samples from NOAA and 11 countries, published as they came out.",
  },
  {
    icon: History,
    title: "Corrections in public",
    text: "When the science changes a score, every past result is restated.",
  },
  {
    icon: BookCheck,
    title: "Where to sample first",
    text: "Lakes ranked by where a lab sample would change the answer.",
  },
  {
    icon: ScanEye,
    title: "How sure it is",
    text: "How much clear water the satellite saw, beside every result.",
  },
  {
    icon: ImageIcon,
    title: "See the water",
    text: "The real Sentinel-2 picture of every lake, with its outline.",
  },
  {
    icon: Calendar,
    title: "12 months from space",
    text: "The clearest image of each month, scored like an assessment.",
  },
  {
    icon: Bell,
    title: "Alerts",
    text: "Browser and email alerts when a watched lake changes level.",
  },
  {
    icon: Database,
    title: "Open data",
    text: "STAC, CSV, GeoJSON and a GEMS/Water export for SDG 6.3.2.",
  },
  {
    icon: Leaf,
    title: "Its own footprint",
    text: "Carbon, energy and water of every assessment, measured.",
  },
];

function Grid({ items }: { items: Feature[] }) {
  return (
    <Stagger className="mt-5 grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
      {items.map(({ icon: Icon, title, text }) => (
        <StaggerItem key={title}>
          <article className="flex h-full lift gap-3 rounded-xl border border-border bg-card p-4">
            <span className="grid size-9 shrink-0 place-items-center rounded-lg bg-aqua-50 text-aqua-700 dark:bg-aqua-950/70 dark:text-aqua-300">
              <Icon className="size-4" aria-hidden />
            </span>
            <div>
              <h4 className="text-sm font-semibold">{title}</h4>
              <p className="mt-0.5 text-sm text-muted-foreground">{text}</p>
            </div>
          </article>
        </StaggerItem>
      ))}
    </Stagger>
  );
}

/** Everything AquaLens does: the original product, and what was added on top of it. */
export function Features() {
  return (
    <section aria-labelledby="features-heading" className="border-t border-border">
      <div className="container py-16 sm:py-24">
        <FadeIn>
          <p className="eyebrow">Everything in AquaLens</p>
          <h2
            id="features-heading"
            className="mt-2 text-3xl font-semibold tracking-tight sm:text-4xl"
          >
            A complete product, and what it gained since.
          </h2>
        </FadeIn>

        <FadeIn className="mt-10">
          <h3 className="flex flex-wrap items-center gap-2 text-lg font-semibold tracking-tight">
            The core
            <span className="rounded-full border border-border px-2.5 py-0.5 text-xs font-medium text-muted-foreground">
              since May 2026
            </span>
          </h3>
        </FadeIn>
        <Grid items={CORE} />

        <FadeIn className="mt-12">
          <h3 className="flex flex-wrap items-center gap-2 text-lg font-semibold tracking-tight">
            Added since
            <span className="rounded-full bg-primary px-2.5 py-0.5 text-xs font-semibold text-primary-foreground">
              New in 1.1 · October 2026
            </span>
          </h3>
        </FadeIn>
        <Grid items={ADDED} />
      </div>
    </section>
  );
}
