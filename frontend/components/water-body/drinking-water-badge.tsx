import { GlassWater } from "lucide-react";

import { cn } from "@/lib/utils";

/** Marks a water body that supplies drinking water. */
export function DrinkingWaterBadge({ className }: { className?: string }) {
  return (
    <span
      className={cn(
        "inline-flex shrink-0 items-center gap-1 rounded-full border border-aqua-500/40 bg-aqua-500/10 px-2 py-0.5 text-2xs font-medium text-aqua-600 dark:text-aqua-300",
        className,
      )}
      title="Supplies drinking water: sampled first, and its alerts stay on screen"
    >
      <GlassWater className="size-3" aria-hidden />
      Drinking water
    </span>
  );
}
