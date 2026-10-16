import { ExternalLink, FileSpreadsheet, FlaskConical, GlassWater } from "lucide-react";

import { FadeIn } from "@/components/motion/fade-in";

const AUDIENCES = [
  {
    icon: GlassWater,
    who: "Drinking-water utilities",
    need: "A warning between lab samples.",
    what: "Watch every source reservoir from space. Flag it as drinking water and its alerts stay on screen until someone acknowledges them.",
  },
  {
    icon: FlaskConical,
    who: "Reservoir and lake managers",
    need: "A lab budget that goes where it counts.",
    what: "The sampling planner ranks your water bodies by the chance that a lab sample would put them in a different risk band than the satellite did.",
  },
  {
    icon: FileSpreadsheet,
    who: "Agencies reporting water quality",
    need: "Coverage for lakes nobody samples.",
    what: "Every assessment is open data, as a STAC catalogue and CSV, with the satellite scene and the science version that produced it.",
  },
] as const;

/** Who AquaLens is for, starting from the failure it exists to catch earlier. */
export function WhoItsFor() {
  return (
    <section aria-labelledby="who-heading" className="border-t border-border bg-surface-0">
      <div className="container py-16 sm:py-24">
        <div className="grid grid-cols-1 gap-10 lg:grid-cols-[1fr_1.3fr] lg:gap-16">
          <FadeIn>
            <p className="font-mono text-2xs tracking-wider text-muted-foreground uppercase">
              Why it matters
            </p>
            <h2
              id="who-heading"
              className="mt-2 font-display text-3xl tracking-tight text-balance sm:text-4xl"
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
                Lab samples are precise but sparse: a few points, a few times a season. Satellites
                see every lake every few days, but only help if the science reading them stays
                right. AquaLens does the screening, and proves the science on every change.
              </p>
              <p>
                The need is widest where monitoring is thinnest. In the 2024 UN-Water report on
                ambient water quality (SDG 6.3.2), only 3&nbsp;% of the data came from the poorer
                half of UN member states.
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
            {AUDIENCES.map(({ icon: Icon, who, need, what }, i) => (
              <FadeIn key={who} delay={i * 0.05}>
                <article className="grid grid-cols-[2.25rem_minmax(0,1fr)] gap-4 rounded-xl border border-border bg-card p-5">
                  <span className="grid size-9 place-items-center rounded-md border border-aqua-500/30 bg-aqua-500/10 text-aqua-600 dark:text-aqua-300">
                    <Icon className="size-4" aria-hidden />
                  </span>
                  <div>
                    <h3 className="font-medium">{who}</h3>
                    <p className="text-sm text-foreground/80">{need}</p>
                    <p className="mt-2 text-sm text-muted-foreground">{what}</p>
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
