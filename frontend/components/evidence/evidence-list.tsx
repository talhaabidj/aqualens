"use client";

import { Check, Trash2 } from "lucide-react";
import { toast } from "sonner";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { useConfirmEvidence, useDeleteEvidence } from "@/hooks/use-evidence";
import { useHydrated } from "@/hooks/use-hydrated";
import type { FieldEvidence, UUID } from "@/lib/api-types";
import { formatRelative } from "@/lib/format";
import { env } from "@/lib/env";
import { actionError } from "@/lib/errors";
import { getOperatorKey } from "@/lib/operator-key";

/**
 * The observations people made at the water. An unverified one (sent without the operator key or
 * an organisation key) is shown but does not change the score; the operator can count it or
 * remove it from here.
 */
export function EvidenceList({ sessionId, items }: { sessionId: UUID; items: FieldEvidence[] }) {
  const hydrated = useHydrated();
  const operator = hydrated && Boolean(getOperatorKey());
  const confirm = useConfirmEvidence(sessionId);
  const remove = useDeleteEvidence(sessionId);
  const fail = (error: unknown) => toast.error(actionError(error, "That did not work"));
  return (
    <Card>
      <CardHeader>
        <CardTitle>Evidence timeline</CardTitle>
      </CardHeader>
      <CardContent>
        {items.length === 0 ? (
          <p className="text-sm text-muted-foreground">
            No field evidence yet. The mobile companion lets the team add observations on the spot.
          </p>
        ) : (
          <ol className="relative space-y-5 border-l border-border pl-6">
            {items.map((ev) => (
              <li key={ev.id} className="relative">
                <span className="absolute left-[-27px] mt-1 size-2.5 rounded-full bg-aqua-500 ring-4 ring-card" />
                <div className="flex flex-wrap items-baseline gap-x-3">
                  <p className="font-medium">
                    {ev.water_color} water · {ev.odor} odor
                  </p>
                  <p className="eyebrow">{formatRelative(ev.created_at)}</p>
                  {ev.verified ? null : (
                    <Badge variant="outline" title="Shown here, but not counted in the score">
                      Unverified · not in the score
                    </Badge>
                  )}
                </div>
                <p className="text-sm text-muted-foreground">
                  Algae: {ev.algae_present ? "yes" : "no"} · Dead fish: {ev.dead_fish_count} ·{" "}
                  Rainfall: {ev.rainfall_mm.toFixed(1)} mm · Complaints: {ev.complaints_count}
                </p>
                {ev.notes ? (
                  <p className="mt-1 rounded-sm border border-border bg-surface-1 p-3 text-sm">
                    {ev.notes}
                  </p>
                ) : null}
                {ev.photo_url ? (
                  // eslint-disable-next-line @next/next/no-img-element
                  <img
                    src={`${env.NEXT_PUBLIC_API_URL}${ev.photo_url}`}
                    alt="Field photo"
                    className="mt-2 h-40 w-full rounded-md border border-border object-cover"
                  />
                ) : null}
                {operator ? (
                  <div className="mt-2 flex flex-wrap gap-2">
                    {ev.verified ? null : (
                      <Button
                        size="sm"
                        variant="outline"
                        disabled={confirm.isPending}
                        onClick={() =>
                          confirm.mutate(ev.id, {
                            onSuccess: () =>
                              toast.success("Counted. The assessment is scored again."),
                            onError: fail,
                          })
                        }
                      >
                        <Check className="size-3.5" aria-hidden /> Count it in the score
                      </Button>
                    )}
                    <Button
                      size="sm"
                      variant="ghost"
                      disabled={remove.isPending}
                      onClick={() =>
                        remove.mutate(ev.id, {
                          onSuccess: () => toast.success("Observation removed"),
                          onError: fail,
                        })
                      }
                    >
                      <Trash2 className="size-3.5" aria-hidden /> Remove
                    </Button>
                  </div>
                ) : null}
              </li>
            ))}
          </ol>
        )}
      </CardContent>
    </Card>
  );
}
