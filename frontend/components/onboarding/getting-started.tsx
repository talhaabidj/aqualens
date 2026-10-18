"use client";

import { AnimatePresence, motion, useReducedMotion } from "framer-motion";
import { ArrowLeft, ArrowRight, Compass } from "lucide-react";
import Link from "next/link";
import { useState } from "react";

import { STEPS } from "@/components/onboarding/steps";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogTitle } from "@/components/ui/dialog";
import { useMounted } from "@/hooks/use-mounted";
import { useStoredState } from "@/hooks/use-stored-state";
import { cn } from "@/lib/utils";

const KEY = "aqualens.onboarding.dismissed";
const parseDismissed = (raw: string) => raw === "true";

/**
 * Nothing monitored yet: how AquaLens works, inline, in three illustrated steps with the first
 * action. It takes the place of the empty overview, so nothing below it moves.
 */
export function GettingStarted() {
  return (
    <section
      aria-labelledby="getting-started-heading"
      className="rounded-2xl border border-border bg-gradient-to-br from-aqua-50 to-card p-6 sm:p-8 dark:from-aqua-950/60"
    >
      <p className="eyebrow">Getting started</p>
      <h2 id="getting-started-heading" className="mt-1 text-2xl font-semibold tracking-tight">
        Assess your first water body
      </h2>
      <ol className="mt-6 grid grid-cols-1 gap-6 md:grid-cols-3">
        {STEPS.map(({ Art, title, body }, i) => (
          <li key={title} className="flex gap-4 md:flex-col md:gap-3">
            <Art className="w-28 shrink-0 md:w-36" />
            <div>
              <p className="text-sm font-semibold">
                <span className="mr-2 text-primary tabular-nums">{i + 1}</span>
                {title}
              </p>
              <p className="mt-1 text-sm leading-relaxed text-muted-foreground">{body}</p>
            </div>
          </li>
        ))}
      </ol>
      <div className="mt-6 flex flex-wrap gap-2">
        <Button asChild>
          <Link href="/monitor">
            Assess a water body
            <ArrowRight className="size-4" aria-hidden />
          </Link>
        </Button>
        <Button asChild variant="outline">
          <Link href="/verified">How the science is checked</Link>
        </Button>
      </div>
    </section>
  );
}

/**
 * The three steps as a short tour in a dialog: it opens by itself on the first visit (over the
 * page, so nothing on the page moves) and from the "How it works" button any time after.
 */
export function WelcomeTour() {
  const [dismissed, setDismissed] = useStoredState(KEY, false, parseDismissed);
  const mounted = useMounted();
  const [manual, setManual] = useState(false);
  const [step, setStep] = useState(0);
  const reduce = useReducedMotion();
  const open = manual || (mounted && !dismissed);
  const last = step === STEPS.length - 1;
  const current = STEPS[step]!;

  const close = () => {
    setDismissed(true);
    setManual(false);
    setStep(0);
  };

  return (
    <>
      <Button variant="outline" onClick={() => setManual(true)}>
        <Compass className="size-4" aria-hidden />
        How it works
      </Button>
      <Dialog open={open} onOpenChange={(next) => (next ? setManual(true) : close())}>
        <DialogContent className="max-w-lg overflow-hidden p-0">
          <div className="flex justify-center bg-gradient-to-br from-aqua-50 to-card px-6 pt-8 pb-4 dark:from-aqua-950/60">
            <AnimatePresence mode="wait" initial={false}>
              <motion.div
                key={step}
                initial={reduce ? false : { opacity: 0, x: 24 }}
                animate={{ opacity: 1, x: 0 }}
                exit={reduce ? { opacity: 0 } : { opacity: 0, x: -24 }}
                transition={{ duration: 0.22, ease: [0.22, 1, 0.36, 1] }}
              >
                <current.Art className="w-56" />
              </motion.div>
            </AnimatePresence>
          </div>
          <div className="space-y-2 px-6 pt-4">
            <p className="eyebrow">
              Welcome to AquaLens · step {step + 1} of {STEPS.length}
            </p>
            <DialogTitle className="text-xl font-semibold tracking-tight">
              {current.title}
            </DialogTitle>
            <DialogDescription className="text-sm leading-relaxed text-muted-foreground">
              {current.body}
            </DialogDescription>
          </div>
          <div className="flex items-center justify-between gap-3 px-6 pt-4 pb-6">
            <div className="flex gap-1.5" aria-hidden>
              {STEPS.map((s, i) => (
                <span
                  key={s.title}
                  className={cn(
                    "h-1.5 rounded-full transition-all duration-300",
                    i === step ? "w-6 bg-primary" : "w-1.5 bg-border",
                  )}
                />
              ))}
            </div>
            <div className="flex gap-2">
              {step > 0 ? (
                <Button variant="ghost" onClick={() => setStep((s) => s - 1)}>
                  <ArrowLeft className="size-4" aria-hidden /> Back
                </Button>
              ) : (
                <Button variant="ghost" onClick={close}>
                  Skip
                </Button>
              )}
              {last ? (
                <Button onClick={close}>Get started</Button>
              ) : (
                <Button onClick={() => setStep((s) => s + 1)}>
                  Next <ArrowRight className="size-4" aria-hidden />
                </Button>
              )}
            </div>
          </div>
        </DialogContent>
      </Dialog>
    </>
  );
}
