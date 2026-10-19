"use client";

import { ArrowRight } from "lucide-react";
import Link from "next/link";

import { GlyphAnswer, GlyphConfidence, GlyphPicture } from "@/components/art/glyphs";
import { FadeIn } from "@/components/motion/fade-in";
import { AssessmentHero } from "@/components/session/assessment-hero";
import { useSession, useSessions } from "@/hooks/use-sessions";
import { waterBodyTitle } from "@/lib/location";

/** Lakes with a real name first (a name made of coordinates says little on a landing page). */
const hasName = (name: string) => /[A-Za-z\u00C0-\u024F]{3}/.test(name.replace(/[NSEW]\b/g, ""));

const NOTES = [
  {
    Glyph: GlyphPicture,
    title: "The water, as the satellite saw it",
    text: "The real image, with the outline that was scored.",
  },
  {
    Glyph: GlyphAnswer,
    title: "The answer first",
    text: "The level, the score and what to do, in one place.",
  },
  {
    Glyph: GlyphConfidence,
    title: "How sure it is",
    text: "How much clear water it saw, and when.",
  },
];

/**
 * A real assessment from this service, as the app shows it: the newest scored one with a satellite
 * picture. Left out when the service has none (or does not answer), so the page never shows a
 * broken preview.
 */
export function ProductPreview() {
  const list = useSessions({ limit: 30 });
  const usable = (list.data ?? []).filter(
    (s) =>
      s.status === "complete" && s.scene_image && s.risk_level && s.confidence !== "insufficient",
  );
  const pick = usable.find((s) => hasName(s.water_body_name)) ?? usable[0];
  const detail = useSession(pick?.id ?? "", { polling: false });
  const session = pick ? detail.data : undefined;
  // Left out, not a skeleton forever, when the assessment cannot be loaded.
  if (!pick || detail.isError) return null;

  return (
    <section aria-labelledby="preview-heading" className="border-t border-border">
      <div className="container py-20 sm:py-28">
        <FadeIn>
          <p className="eyebrow">See an assessment</p>
          <h2
            id="preview-heading"
            className="mt-2 max-w-3xl text-3xl font-semibold tracking-tight text-balance sm:text-4xl"
          >
            One look tells you where you stand.
          </h2>
          <p className="mt-3 max-w-2xl text-muted-foreground">
            A real assessment from this service, exactly as the app shows it.
          </p>
        </FadeIn>

        <FadeIn className="mt-10">
          <div className="motion-safe:animate-[float-y_7s_ease-in-out_infinite]">
            <div className="overflow-hidden rounded-2xl border border-border bg-background shadow-elev-4">
              <div className="flex items-center gap-3 border-b border-border bg-surface-1 px-4 py-2.5">
                <span className="flex gap-1.5" aria-hidden>
                  <span className="size-2.5 rounded-full bg-risk-high/70" />
                  <span className="size-2.5 rounded-full bg-risk-medium/80" />
                  <span className="size-2.5 rounded-full bg-risk-low/80" />
                </span>
                <span className="min-w-0 flex-1 truncate rounded-md bg-background px-3 py-1 text-center text-xs text-muted-foreground">
                  AquaLens ·{" "}
                  {waterBodyTitle({
                    name: pick.water_body_name,
                    lat: pick.water_body_latitude,
                    lng: pick.water_body_longitude,
                  })}
                </span>
              </div>
              <div className="p-3 sm:p-6">
                {session ? (
                  <AssessmentHero session={session} />
                ) : (
                  <div className="grid grid-cols-1 overflow-hidden rounded-2xl border border-border lg:grid-cols-[1.1fr_1fr]">
                    <div className="aspect-[3/2] animate-shimmer shimmer" />
                    <div className="space-y-4 p-8">
                      <div className="h-10 w-40 animate-shimmer rounded-md shimmer" />
                      <div className="h-5 w-full animate-shimmer rounded shimmer" />
                      <div className="h-4 w-2/3 animate-shimmer rounded shimmer" />
                    </div>
                  </div>
                )}
              </div>
            </div>
          </div>
        </FadeIn>

        <FadeIn className="mt-8">
          <ul className="grid grid-cols-1 gap-3 md:grid-cols-3">
            {NOTES.map(({ Glyph, title, text }, i) => (
              <li key={title} className="group flex items-start gap-3">
                <Glyph className="size-11" />
                <div>
                  <p className="text-sm font-semibold">
                    <span className="mr-1.5 text-primary tabular-nums">{i + 1}</span>
                    {title}
                  </p>
                  <p className="text-sm text-muted-foreground">{text}</p>
                </div>
              </li>
            ))}
          </ul>
          <Link
            href={`/sessions/${pick.id}`}
            className="mt-6 inline-flex items-center gap-1 text-sm font-medium text-primary underline-offset-4 hover:underline"
          >
            Open this assessment <ArrowRight className="size-4" aria-hidden />
          </Link>
        </FadeIn>
      </div>
    </section>
  );
}
