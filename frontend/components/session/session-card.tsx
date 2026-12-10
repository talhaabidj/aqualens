import { ChevronRight, Loader2 } from "lucide-react";
import Link from "next/link";

import { ScenePicture } from "@/components/session/scene-picture";
import type { MonitoringSessionListItem, RiskLevel } from "@/lib/api-types";
import { formatDate, formatRelative } from "@/lib/format";
import { waterBodyTitle } from "@/lib/location";
import { cn } from "@/lib/utils";

const LEVEL: Record<RiskLevel, { label: string; chip: string }> = {
  low: {
    label: "Low",
    chip: "border-risk-low/40 bg-risk-low/12 text-risk-low-fg dark:text-risk-low",
  },
  medium: {
    label: "Medium",
    chip: "border-risk-medium/45 bg-risk-medium/12 text-risk-medium-fg dark:text-risk-medium",
  },
  high: {
    label: "High",
    chip: "border-risk-high/45 bg-risk-high/10 text-risk-high-fg dark:text-risk-high",
  },
};

/** One assessment in a list: the picture, the water, when the satellite saw it, and the result. */
export function SessionCard({ session }: { session: MonitoringSessionListItem }) {
  const title = waterBodyTitle({
    name: session.water_body_name,
    lat: session.water_body_latitude,
    lng: session.water_body_longitude,
  });
  const running = session.status === "processing" || session.status === "pending";
  const unscored = session.confidence === "insufficient";
  const level = !unscored && session.risk_level ? LEVEL[session.risk_level] : null;
  const chip = "rounded-full border px-2.5 py-0.5 text-xs font-medium whitespace-nowrap";
  const result = running ? (
    <span className="inline-flex items-center gap-1.5 text-sm whitespace-nowrap text-muted-foreground">
      <Loader2 className="size-4 animate-spin" aria-hidden /> Running
    </span>
  ) : session.status === "failed" ? (
    <span className={cn(chip, "border-border text-muted-foreground")}>Stopped</span>
  ) : unscored ? (
    <span className={cn(chip, "border-border text-muted-foreground")}>No clear view</span>
  ) : level && session.risk_score !== null ? (
    <span className="inline-flex items-center gap-3">
      <span className={cn(chip, level.chip)}>{level.label}</span>
      <span className="text-lg font-semibold tabular-nums sm:w-8 sm:text-right">
        {Math.round(session.risk_score * 100)}
      </span>
    </span>
  ) : null;
  return (
    <Link
      href={`/sessions/${session.id}`}
      prefetch={false}
      className="group flex items-center gap-3 rounded-lg p-2 transition-colors hover:bg-secondary/60 sm:gap-4"
    >
      <ScenePicture
        image={session.scene_image}
        alt=""
        level={session.risk_level}
        showOutline={false}
        caption={false}
        renderWidth={240} // shown at most 112 px wide: 240 covers 2x screens
        className="w-20 shrink-0 rounded-md sm:w-28"
      />
      <div className="min-w-0 flex-1">
        <p className="truncate font-medium group-hover:text-primary">{title}</p>
        <p className="mt-0.5 text-sm text-muted-foreground">
          {session.scene_capture_date
            ? `Image of ${formatDate(session.scene_capture_date)}`
            : running
              ? "Looking for a clear image…"
              : "No image used"}
          <span className="hidden sm:inline"> · assessed {formatRelative(session.created_at)}</span>
        </p>
        {/* Phones: the result sits under the name, so the name keeps the width. */}
        {result ? <div className="mt-1.5 sm:hidden">{result}</div> : null}
      </div>
      <div className="flex shrink-0 items-center gap-3">
        {result ? <div className="hidden sm:block">{result}</div> : null}
        <ChevronRight
          className="size-4 text-muted-foreground transition-transform group-hover:translate-x-0.5"
          aria-hidden
        />
      </div>
    </Link>
  );
}
