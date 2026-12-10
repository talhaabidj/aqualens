import { cn } from "@/lib/utils";

const TIERS = [
  {
    color: "var(--risk-low)",
    label: "Low",
    range: "0–32",
    hint: "No sign of the algae build-up of WHO alert level 1.",
  },
  {
    color: "var(--risk-medium)",
    label: "Medium",
    range: "33–65",
    hint: "Reads like WHO alert level 1: algae building up.",
  },
  {
    color: "var(--risk-high)",
    label: "High",
    range: "66–100",
    hint: "Reads like WHO alert level 2: a bloom may be under way.",
  },
] as const;

/**
 * A small, screen-reader-friendly legend explaining what the risk colours mean. It says what each
 * level is, not what to do: the action is the assessment's own recommendation and urgency, and a
 * fixed "sample within a week" beside a "routine" recommendation contradicted it (QA doc 28, P0-5).
 */
export function RiskLegend({ className }: { className?: string }) {
  return (
    <div
      role="group"
      aria-label="Risk score legend"
      className={cn(
        "flex flex-col gap-2 rounded-md border border-border bg-surface-1/60 p-3 text-xs",
        className,
      )}
    >
      <p className="eyebrow">How to read the score</p>
      <ul className="space-y-1.5">
        {TIERS.map((tier) => (
          <li key={tier.label} className="flex items-center gap-2.5">
            <span
              aria-hidden
              className="inline-block size-2.5 shrink-0 rounded-full"
              style={{ backgroundColor: tier.color }}
            />
            <span className="font-medium text-foreground">{tier.label}</span>
            <span className="font-mono text-muted-foreground">{tier.range}</span>
            <span className="text-muted-foreground">— {tier.hint}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}
