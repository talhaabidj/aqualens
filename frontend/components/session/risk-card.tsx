import { ShieldAlert } from "lucide-react";

import { RiskBadge } from "@/components/session/risk-badge";
import { RiskLegend } from "@/components/session/risk-legend";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { TermInfo } from "@/components/ui/term-info";
import type { CitizenSummary, RiskAssessment, RiskLevel } from "@/lib/api-types";
import type { GlossaryKey } from "@/lib/glossary";

const LEVEL_KEY: Record<RiskLevel, GlossaryKey> = {
  low: "riskLow",
  medium: "riskMedium",
  high: "riskHigh",
};

/**
 * Whether a summary shown on the same page already quotes the score's limitations word for word
 * (the deterministic summary's "What we could not check" ends with them), so the card leaves its
 * own copy out instead of printing the paragraph twice.
 */
export function summaryQuotesLimitations(
  risk: RiskAssessment,
  summary: CitizenSummary | null | undefined,
): boolean {
  const limitations = risk.limitations?.trim();
  return Boolean(limitations && summary?.what_we_could_not_check.includes(limitations));
}

export function RiskCard({
  risk,
  hideLimitations = false,
}: {
  risk: RiskAssessment;
  /** True when the same text is already on the page (see `summaryQuotesLimitations`). */
  hideLimitations?: boolean;
}) {
  return (
    <Card>
      <CardHeader>
        <CardTitle className="inline-flex items-center gap-2 text-lg">
          Risk assessment
          <TermInfo termKey="riskScore" />
        </CardTitle>
      </CardHeader>
      <CardContent>
        <div className="flex flex-col gap-6 sm:flex-row sm:items-center">
          <RiskBadge level={risk.level} score={risk.score} />
          <div className="flex flex-1 flex-col gap-4">
            <div className="flex flex-wrap items-center gap-3">
              <Badge
                variant={badgeVariantForLevel(risk.level)}
                className="inline-flex items-center gap-1 px-3 py-1 text-xs"
              >
                {risk.level}
                <TermInfo termKey={LEVEL_KEY[risk.level]} className="text-current" />
              </Badge>
              <span className="inline-flex items-center gap-1.5 eyebrow">
                <ShieldAlert className="size-3.5" />
                Urgency · {risk.urgency}
                <TermInfo termKey="urgency" />
              </span>
            </div>
            <p className="text-sm leading-relaxed font-medium">{risk.recommendation}</p>
            <p className="flex items-start gap-1.5 text-sm leading-relaxed text-muted-foreground">
              <span className="flex-1">{risk.reasoning}</span>
              <TermInfo termKey="reasoning" />
            </p>
          </div>
        </div>

        <RiskLegend className="mt-6" />

        {hideLimitations ? null : (
          <div className="mt-4 rounded-md border border-risk-high/30 bg-risk-high/10 p-4 text-sm">
            <p className="inline-flex items-center gap-1.5 eyebrow text-risk-high-fg dark:text-risk-high">
              Limitations
              <TermInfo termKey="limitations" />
            </p>
            <p className="mt-1 text-foreground/85">{risk.limitations}</p>
          </div>
        )}
      </CardContent>
    </Card>
  );
}

function badgeVariantForLevel(level: string) {
  if (level === "high") return "danger" as const;
  if (level === "medium") return "warning" as const;
  return "success" as const;
}
