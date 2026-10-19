import { ExternalLink } from "lucide-react";

import { GlyphAgency, GlyphReservoir, GlyphUtility } from "@/components/art/glyphs";

import { FadeIn } from "@/components/motion/fade-in";

const AUDIENCES = [
  {
    Art: GlyphUtility,
    who: "Drinking-water utilities",
    need: "A warning between lab samples.",
    what: "Watch every source reservoir from space; its alerts stay on screen until someone acknowledges them.",
  },
  {
    Art: GlyphReservoir,
    who: "Reservoir and lake managers",
    need: "A lab budget that goes where it counts.",
    what: "A ranked list of where a lab sample is most likely to change what the satellite says.",
  },
  {
    Art: GlyphAgency,
    who: "Agencies reporting water quality",
    need: "Coverage for lakes nobody samples.",
    what: "Every assessment is open data (STAC and CSV), with the image and the science version behind it.",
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
            <div className="space-y-4 mt-5 text-muted-foreground">
              <p>
                On 2 August 2014 a cyanobacteria bloom surrounded the Lake Erie intake that supplies
                Toledo, Ohio. The toxin microcystin got through treatment, and more than 400,000
                people were told not to drink their tap water until 4 August.
              </p>
              <p>
                Lab samples are precise but few. Satellites see every lake every few days. AquaLens
                uses the images to tell you where to look first, and in the poorer half of the
                world, where only 3&nbsp;% of water-quality data comes from, they may be all there
                is.
              </p>
            </div>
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
              <li>
                <a
                  href="https://gemstat.org/2024-sdg-632/"
                  target="_blank"
                  rel="noreferrer"
                  className="inline-flex items-center gap-1 underline-offset-4 hover:text-foreground hover:underline"
                >
                  UNEP GEMS/Water: SDG 6.3.2 progress report, 2024
                  <ExternalLink className="size-3" aria-hidden />
                </a>
              </li>
            </ul>
          </FadeIn>

          <div className="grid grid-cols-1 gap-3 self-start">
            {AUDIENCES.map(({ Art, who, need, what }, i) => (
              <FadeIn key={who} delay={i * 0.05}>
                <article className="group flex lift items-center gap-5 rounded-2xl border border-border bg-card p-5 shadow-elev-1">
                  <Art className="size-14" />
                  <div>
                    <h3 className="font-semibold">{who}</h3>
                    <p className="text-sm text-foreground/80">{need}</p>
                    <p className="mt-1.5 text-sm text-muted-foreground">{what}</p>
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
