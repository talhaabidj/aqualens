"use client";

import { GlassWater } from "lucide-react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import { useUpdateWaterBody } from "@/hooks/use-water-bodies";
import type { WaterBody } from "@/lib/api-types";
import { actionError } from "@/lib/errors";

/** Mark or unmark a water body as a drinking-water source. */
export function DrinkingWaterToggle({ waterBody }: { waterBody: WaterBody }) {
  const update = useUpdateWaterBody(waterBody.id);
  const on = waterBody.drinking_water_source;
  return (
    <Button
      variant={on ? "secondary" : "outline"}
      size="sm"
      aria-pressed={on}
      disabled={update.isPending}
      title="A drinking-water source is ranked first for lab sampling, and its alerts stay on screen until dismissed."
      onClick={() =>
        update.mutate(
          { drinking_water_source: !on },
          {
            onSuccess: (wb) =>
              toast.success(
                wb.drinking_water_source
                  ? "Marked as a drinking-water source"
                  : "No longer marked as a drinking-water source",
                {
                  description: wb.drinking_water_source
                    ? "It now ranks first for sampling, and its alerts stay on screen."
                    : undefined,
                },
              ),
            onError: (error) =>
              toast.error("Could not change the drinking-water flag", {
                description: actionError(error, "Try again in a moment."),
              }),
          },
        )
      }
    >
      <GlassWater className="size-3.5" aria-hidden />
      {on ? "Drinking-water source" : "Mark as drinking water"}
    </Button>
  );
}
