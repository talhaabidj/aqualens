"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useState } from "react";
import { toast } from "sonner";

import { SectionCard } from "@/components/app/section-card";
import { GlyphLab } from "@/components/art/glyphs";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { useMounted } from "@/hooks/use-mounted";
import { api } from "@/lib/api-client";
import type { LabMatchUp, LabPair } from "@/lib/api-types";
import { formatDate } from "@/lib/format";
import { getOperatorKey } from "@/lib/operator-key";
import { queryKeys } from "@/lib/query-keys";
import { cn } from "@/lib/utils";

/** "On 5 of 7 lab days the satellite was in the lab's WHO band" from the match-up summary. */
export function matchLead(m: LabMatchUp): string {
  if (m.samples === 0) return "No lab samples yet.";
  if (m.paired === 0)
    return `${m.samples} lab ${m.samples === 1 ? "sample" : "samples"}; none within ${m.window_days} day of a satellite look yet.`;
  const diff =
    m.median_difference_ug_l === null
      ? ""
      : `; the satellite read ${Math.abs(m.median_difference_ug_l).toFixed(1)} µg/L ${m.median_difference_ug_l >= 0 ? "higher" : "lower"} than the lab in the middle case`;
  return `On ${m.same_band} of ${m.paired} lab ${m.paired === 1 ? "day" : "days"} with a satellite look within ${m.window_days} day, the satellite was in the lab's WHO band${diff}.`;
}

function PairRow({ pair }: { pair: LabPair }) {
  return (
    <li className="grid grid-cols-[1fr_auto_auto] items-center gap-x-4 py-2 text-sm">
      <span>
        {formatDate(pair.sampled_at)}
        {pair.station ? <span className="text-muted-foreground"> · {pair.station}</span> : null}
      </span>
      <span className="text-right font-mono tabular-nums">
        {pair.lab.toFixed(1)} <span className="text-xs text-muted-foreground">lab</span>
      </span>
      <span className="text-right font-mono tabular-nums">
        {pair.satellite === null ? (
          <span className="text-xs text-muted-foreground">no look within a day</span>
        ) : (
          <>
            {pair.session_id ? (
              <Link
                href={`/sessions/${pair.session_id}`}
                className="underline-offset-4 hover:underline"
              >
                {pair.satellite.toFixed(1)}
              </Link>
            ) : (
              pair.satellite.toFixed(1)
            )}{" "}
            <span
              className={cn(
                "text-xs",
                pair.same_band
                  ? "text-risk-low-fg dark:text-risk-low"
                  : "text-risk-medium-fg dark:text-risk-medium",
              )}
            >
              {pair.same_band ? "same band" : "other band"}
            </span>
          </>
        )}
      </span>
    </li>
  );
}

/** The card from a loaded match-up; the page's component fetches and uploads. */
export function LabSamplesCardView({
  match,
  operator,
  onUpload,
  uploading,
}: {
  match: LabMatchUp | undefined;
  operator: boolean;
  onUpload?: (csv: string) => void;
  uploading?: boolean;
}) {
  const [csv, setCsv] = useState("");
  if (!match) return null;
  if (match.samples === 0 && !operator) return null;
  return (
    <SectionCard
      id="lab-heading"
      glyph={GlyphLab}
      title="Your lab samples beside the satellite"
      lead={matchLead(match)}
    >
      {match.pairs.length ? (
        <ul className="divide-y divide-border">
          {match.pairs
            .slice()
            .reverse()
            .slice(0, 12)
            .map((p) => (
              <PairRow key={`${p.sampled_at}-${p.station ?? ""}-${p.lab}`} pair={p} />
            ))}
        </ul>
      ) : null}
      <p className="mt-3 text-xs text-muted-foreground">
        Chlorophyll-a in µg/L; bands are the WHO alert levels (12 and 24). A lab day is paired with
        the satellite look within {match.window_days} day of it. Screening, not a lab result.
      </p>
      {operator && onUpload ? (
        <form
          className="space-y-2 mt-4"
          onSubmit={(e) => {
            e.preventDefault();
            if (csv.trim()) onUpload(csv);
          }}
        >
          <label htmlFor="lab-csv" className="text-sm font-medium">
            Add lab samples (CSV with a header: sampled_at, chla_ug_l, optional station)
          </label>
          <Textarea
            id="lab-csv"
            rows={4}
            value={csv}
            onChange={(e) => setCsv(e.target.value)}
            placeholder={"sampled_at,chla_ug_l,station\n2026-10-21,15.2,Intake"}
            className="font-mono text-xs"
          />
          <Button type="submit" size="sm" disabled={uploading || !csv.trim()}>
            {uploading ? "Adding…" : "Add samples"}
          </Button>
        </form>
      ) : null}
    </SectionCard>
  );
}

/** A utility's own lab samples beside the satellite series for this water body. Visitors see
 *  the comparison when samples exist; the operator can add a CSV. */
export function LabSamplesCard({ waterBodyId }: { waterBodyId: string }) {
  const mounted = useMounted();
  const operator = mounted && Boolean(getOperatorKey());
  const qc = useQueryClient();
  const match = useQuery({
    queryKey: queryKeys.labMatch(waterBodyId),
    queryFn: () => api.labMatch(waterBodyId),
    staleTime: 60_000,
  });
  const upload = useMutation({
    mutationFn: (csv: string) => api.uploadLabSamples(waterBodyId, csv),
    onSuccess: (r) => {
      toast.success(`${r.added} lab ${r.added === 1 ? "sample" : "samples"} added`);
      qc.invalidateQueries({ queryKey: queryKeys.labMatch(waterBodyId) });
      qc.invalidateQueries({ queryKey: queryKeys.labSamples(waterBodyId) });
    },
    onError: (error) =>
      toast.error("Could not add the samples", {
        description: error instanceof Error ? error.message : undefined,
      }),
  });
  return (
    <LabSamplesCardView
      match={match.data}
      operator={operator}
      onUpload={(csv) => upload.mutate(csv)}
      uploading={upload.isPending}
    />
  );
}
