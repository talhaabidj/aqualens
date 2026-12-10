"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Loader2, RefreshCw } from "lucide-react";
import { useRouter } from "next/navigation";
import { toast } from "sonner";

import { Button, type ButtonProps } from "@/components/ui/button";
import { api } from "@/lib/api-client";
import { formatDate } from "@/lib/format";
import { readPrefs, windowEndingToday } from "@/lib/preferences";
import { queryKeys } from "@/lib/query-keys";

/** "No new satellite image since 21 Oct 2026", or without a date when the scene has none. */
export function reusedTitle(sceneDate: string | null | undefined): string {
  return sceneDate
    ? `No new satellite image since ${formatDate(sceneDate)}`
    : "The newest satellite image is already assessed";
}

/**
 * A new assessment of a water body that is already monitored: the same outline, the window and
 * cloud limit from Settings (or the ones given), no wizard. Opens the new assessment, which shows
 * its progress.
 */
export function AssessAgainButton({
  waterBodyId,
  label = "Assess again",
  lookbackDays,
  minCloud,
  ...props
}: {
  waterBodyId: string;
  label?: string;
  /** Look back this many days instead of the Settings window. */
  lookbackDays?: number;
  /** Allow at least this much cloud (%), whatever Settings says. */
  minCloud?: number;
} & Omit<ButtonProps, "onClick">) {
  const router = useRouter();
  const qc = useQueryClient();
  const start = useMutation({
    mutationFn: (force: boolean) => {
      const prefs = readPrefs();
      return api.createSession({
        water_body_id: waterBodyId,
        ...windowEndingToday(lookbackDays ?? prefs.defaultLookbackDays),
        max_cloud_cover: Math.max(prefs.defaultCloud, minCloud ?? 0),
        force,
      });
    },
    onSuccess: (session) => {
      qc.invalidateQueries({ queryKey: queryKeys.allSessions });
      if (session.reused) {
        // The newest satellite image was already assessed: show that result, offer a run anyway.
        toast.info(reusedTitle(session.scene_capture_date), {
          description: "Showing the result already made from it.",
          action: { label: "Run again anyway", onClick: () => start.mutate(true) },
        });
      }
      router.push(`/sessions/${session.id}`);
    },
    onError: (error) =>
      toast.error("Could not start the assessment", {
        description: error instanceof Error ? error.message : undefined,
      }),
  });
  return (
    <Button
      {...props}
      onClick={() => start.mutate(false)}
      disabled={start.isPending || props.disabled}
    >
      {start.isPending ? (
        <Loader2 className="size-4 animate-spin" aria-hidden />
      ) : (
        <RefreshCw className="size-4" aria-hidden />
      )}
      {label}
    </Button>
  );
}
