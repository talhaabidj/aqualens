import { HelpCircle } from "lucide-react";

import { ACTIVITY_GLYPH } from "@/components/art/glyphs";
import { Stagger, StaggerItem } from "@/components/motion/stagger";
import type { ActivityVerdict, CitizenSummary } from "@/lib/api-types";
import { cn } from "@/lib/utils";
import { TermInfo } from "@/components/ui/term-info";

const VERDICT: Record<ActivityVerdict, { label: string; chip: string }> = {
  ok: {
    label: "No warning signs",
    chip: "border-risk-low/40 bg-risk-low/12 text-risk-low-fg dark:text-risk-low",
  },
  care: {
    label: "Take care",
    chip: "border-risk-medium/45 bg-risk-medium/12 text-risk-medium-fg dark:text-risk-medium",
  },
  avoid: {
    label: "Avoid",
    chip: "border-risk-high/45 bg-risk-high/10 text-risk-high-fg dark:text-risk-high",
  },
  treat: {
    label: "Treat first",
    chip: "border-sky-500/40 bg-sky-500/10 text-sky-700 dark:text-sky-300",
  },
};

/** The plain limitation only: the model notes appended after it are in "How the score was worked out". */
function firstSentences(text: string, count: number): string {
  const parts = text.match(/[^.!?]+[.!?]+(\s|$)/g);
  return parts ? parts.slice(0, count).join("").trim() : text;
}

/**
 * What a reading means for everyday uses of the water (swimming, pets, fishing, drinking), one
 * illustrated card each. The verdicts follow the deterministic risk band; drinking is never "ok":
 * a satellite cannot see bacteria or dissolved chemicals.
 */
export function ActivityCards({ summary }: { summary: CitizenSummary }) {
  if (!summary.activities?.length) return null;
  return (
    <section aria-labelledby="activities-heading" className="space-y-4">
      <div>
        <h2 id="activities-heading" className="text-lg font-semibold tracking-tight">
          What it means for you
        </h2>
        <p className="text-sm text-muted-foreground">For everyday uses of this water, today.</p>
      </div>
      <Stagger className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4">
        {summary.activities.map((activity) => {
          const Art = ACTIVITY_GLYPH[activity.key];
          const v = VERDICT[activity.verdict];
          return (
            <StaggerItem key={activity.key}>
              <article className="group flex h-full lift flex-col gap-3 rounded-2xl border border-border bg-card p-4 shadow-elev-1">
                <div className="flex items-center justify-between gap-2">
                  <Art className="size-12" />
                  <span
                    className={cn(
                      "rounded-full border px-2.5 py-0.5 text-xs font-medium whitespace-nowrap",
                      v.chip,
                    )}
                  >
                    {v.label}
                  </span>
                </div>
                <div>
                  <h3 className="text-sm font-semibold">{activity.label}</h3>
                  <p className="mt-1 text-sm leading-relaxed text-muted-foreground">
                    {activity.text}
                  </p>
                </div>
              </article>
            </StaggerItem>
          );
        })}
      </Stagger>
      <p className="flex items-start gap-2 text-sm text-muted-foreground">
        <HelpCircle className="mt-0.5 size-4 shrink-0" aria-hidden />
        <span>
          <span className="inline-flex items-center gap-1 font-medium text-foreground">
            What a satellite cannot see: <TermInfo termKey="cannotSee" />
          </span>{" "}
          {firstSentences(summary.what_we_could_not_check, 2)}
        </span>
      </p>
    </section>
  );
}
