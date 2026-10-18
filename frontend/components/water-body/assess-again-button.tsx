"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Loader2, RefreshCw } from "lucide-react";
import { useRouter } from "next/navigation";
import { toast } from "sonner";

import { Button, type ButtonProps } from "@/components/ui/button";
import { api } from "@/lib/api-client";
import { readPrefs, windowEndingToday } from "@/lib/preferences";
import { queryKeys } from "@/lib/query-keys";

/**
 * A new assessment of a water body that is already monitored: the same outline, the window and
 * cloud limit from Settings, no wizard. Opens the new assessment, which shows its progress.
 */
export function AssessAgainButton({
  waterBodyId,
  label = "Assess again",
  ...props
}: { waterBodyId: string; label?: string } & Omit<ButtonProps, "onClick">) {
  const router = useRouter();
  const qc = useQueryClient();
  const start = useMutation({
    mutationFn: () => {
      const prefs = readPrefs();
      return api.createSession({
        water_body_id: waterBodyId,
        ...windowEndingToday(prefs.defaultLookbackDays),
        max_cloud_cover: prefs.defaultCloud,
      });
    },
    onSuccess: (session) => {
      qc.invalidateQueries({ queryKey: queryKeys.sessions() });
      router.push(`/sessions/${session.id}`);
    },
    onError: (error) =>
      toast.error("Could not start the assessment", {
        description: error instanceof Error ? error.message : undefined,
      }),
  });
  return (
    <Button {...props} onClick={() => start.mutate()} disabled={start.isPending || props.disabled}>
      {start.isPending ? (
        <Loader2 className="size-4 animate-spin" aria-hidden />
      ) : (
        <RefreshCw className="size-4" aria-hidden />
      )}
      {label}
    </Button>
  );
}
