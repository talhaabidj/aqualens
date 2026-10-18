import { ArrowRight, History } from "lucide-react";

import { Card, CardContent } from "@/components/ui/card";
import type { Restatement, RiskLevel } from "@/lib/api-types";
import { formatDate } from "@/lib/format";
import { cn } from "@/lib/utils";

const LEVEL_CLASS: Record<RiskLevel, string> = {
  low: "text-risk-low-fg dark:text-risk-low",
  medium: "text-risk-medium-fg dark:text-risk-medium",
  high: "text-risk-high-fg dark:text-risk-high",
};

/**
 * Public correction notice: shown when this assessment was re-scored after a
 * change to AquaLens's science. People who acted on the earlier number see what
 * changed, when, why, and where the release notes are.
 */
export function RestatementNotice({ restatements }: { restatements: Restatement[] }) {
  const latest = restatements[0];
  if (!latest) return null;
  const levelChanged = latest.old_level !== latest.new_level;

  return (
    <Card
      role="region"
      aria-labelledby="restatement-title"
      className="border-sky-500/40 bg-sky-500/5"
    >
      <CardContent className="flex items-start gap-3 p-5">
        <History className="mt-0.5 size-5 shrink-0 text-sky-500" aria-hidden="true" />
        <div className="space-y-2 min-w-0 text-sm">
          <p id="restatement-title" className="font-medium">
            This assessment was corrected on {formatDate(latest.created_at)}
          </p>
          <p role="status" className="flex flex-wrap items-center gap-x-2 gap-y-1">
            <span>
              Score {(latest.old_score * 100).toFixed(1)}
              <span className="sr-only"> changed to </span>
            </span>
            <ArrowRight className="size-4" aria-hidden="true" />
            <span className="font-medium">{(latest.new_score * 100).toFixed(1)}</span>
            {levelChanged ? (
              <span>
                · level{" "}
                <span className={cn("font-medium", LEVEL_CLASS[latest.old_level])}>
                  {latest.old_level}
                </span>
                <span aria-hidden="true"> → </span>
                <span className="sr-only"> changed to </span>
                <span className={cn("font-medium", LEVEL_CLASS[latest.new_level])}>
                  {latest.new_level}
                </span>
              </span>
            ) : null}
          </p>
          <p className="text-muted-foreground">
            Why: {latest.reason} (AquaLens science {latest.from_version} → {latest.to_version}, same
            satellite scene).
          </p>
          {latest.release_url ? (
            <a
              href={latest.release_url}
              className="inline-flex items-center gap-1 font-medium text-sky-600 underline-offset-4 hover:underline dark:text-sky-400"
              target="_blank"
              rel="noopener noreferrer"
            >
              Read the release notes
            </a>
          ) : null}
          {restatements.length > 1 ? (
            <p className="text-xs text-muted-foreground">
              {restatements.length - 1} earlier correction{restatements.length > 2 ? "s" : ""} on
              record.
            </p>
          ) : null}
        </div>
      </CardContent>
    </Card>
  );
}
