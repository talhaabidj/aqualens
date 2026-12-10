import { FadeIn } from "@/components/motion/fade-in";
import { STEPS } from "@/components/onboarding/steps";

/** The three steps, as the app's onboarding shows them. */
export function HowItWorks() {
  return (
    <section
      id="how-it-works"
      aria-labelledby="how-heading"
      className="scroll-mt-20 border-t border-border"
    >
      <div className="container py-20 sm:py-28">
        <FadeIn>
          <p className="eyebrow">How it works</p>
          <h2 id="how-heading" className="mt-2 text-3xl font-semibold tracking-tight sm:text-4xl">
            From a lake on the map to an answer in a minute.
          </h2>
        </FadeIn>
        <ol className="mt-10 grid grid-cols-1 gap-10 md:grid-cols-3">
          {STEPS.map(({ Art, title, body }, i) => (
            <FadeIn as="li" key={title} delay={i * 0.08}>
              <Art className="w-44" />
              <p className="mt-4 font-semibold">
                <span className="mr-2 text-primary tabular-nums">{i + 1}</span>
                {title}
              </p>
              <p className="mt-1 text-muted-foreground">{body}</p>
            </FadeIn>
          ))}
        </ol>
      </div>
    </section>
  );
}
