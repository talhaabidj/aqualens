import { ExternalLink } from "lucide-react";

import { GlyphAgency, GlyphReservoir, GlyphUtility } from "@/components/art/glyphs";

import { FadeIn } from "@/components/motion/fade-in";

const AUDIENCES = [
  {
    Art: GlyphUtility,
    who: "Drinking-water utilities",
    what: "A warning between lab samples, for every source reservoir.",
  },
  {
    Art: GlyphReservoir,
    who: "Reservoir and lake managers",
    what: "Where a lab sample would tell you most, ranked.",
  },
  {
    Art: GlyphAgency,
    who: "Agencies reporting water quality",
    what: "Lakes nobody samples, as open data for your reports.",
  },
] as const;

/** Who AquaLens is for, starting from the failure it exists to catch earlier. */
export function WhoItsFor() {
  return (
    <section aria-labelledby="who-heading" className="border-t border-border bg-surface-1/50">
      <div className="container py-20 sm:py-28">
        <div className="grid grid-cols-1 gap-10 lg:grid-cols-[1fr_1.3fr] lg:gap-16">
          <FadeIn>
            <p className="eyebrow">Why it matters</p>
            <h2
              id="who-heading"
              className="mt-2 text-3xl font-semibold tracking-tight text-balance sm:text-4xl"
            >
              A bloom at the intake can shut off a city&rsquo;s tap water.
            </h2>
            <p className="mt-5 text-muted-foreground">
              In August 2014 a bloom at the Lake Erie intake left more than 400,000 people in
              Toledo, Ohio, without safe tap water for two days. Lab samples are precise but few; a
              satellite sees every lake every few days and shows where to look first.
            </p>
            <ul className="space-y-1 mt-5 text-2xs text-muted-foreground">
              <li>
                <a
                  href="https://circleofblue.org/2014/world/toledo-issues-emergency-warning-residents-drink-water"
                  target="_blank"
                  rel="noreferrer"
                  className="inline-flex items-center gap-1 underline-offset-4 hover:text-foreground hover:underline"
                >
                  Circle of Blue, 2 August 2014 (with the 4 August update)
                  <ExternalLink className="size-3" aria-hidden />
                </a>
              </li>
            </ul>
          </FadeIn>

          <div className="grid grid-cols-1 gap-3 self-start">
            {AUDIENCES.map(({ Art, who, what }, i) => (
              <FadeIn key={who} delay={i * 0.05}>
                <article className="group flex lift items-center gap-5 rounded-2xl border border-border bg-card p-5 shadow-elev-1">
                  <Art className="size-14" />
                  <div>
                    <h3 className="font-semibold">{who}</h3>
                    <p className="text-sm text-muted-foreground">{what}</p>
                  </div>
                </article>
              </FadeIn>
            ))}
            <p className="px-1 text-2xs text-muted-foreground">
              Advisory screening only: AquaLens does not replace laboratory testing or a
              utility&rsquo;s own monitoring obligations.
            </p>
          </div>
        </div>
      </div>
    </section>
  );
}
