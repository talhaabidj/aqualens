import type { ReactNode } from "react";

import { cn } from "@/lib/utils";

/**
 * An illustrated state for "nothing here yet", "not found" and "could not load": a drawing, one
 * line on what happened, one on what to do, and the action that does it.
 */
export function EmptyState({
  art,
  title,
  body,
  action,
  className,
}: {
  art: ReactNode;
  title: string;
  body?: ReactNode;
  action?: ReactNode;
  className?: string;
}) {
  return (
    <div
      className={cn(
        "flex flex-col items-center gap-4 rounded-2xl border border-dashed border-border px-6 py-12 text-center",
        className,
      )}
    >
      {art}
      <div className="space-y-1.5 max-w-md">
        <h2 className="text-lg font-semibold tracking-tight">{title}</h2>
        {body ? <p className="text-sm leading-relaxed text-muted-foreground">{body}</p> : null}
      </div>
      {action ? <div className="flex flex-wrap justify-center gap-2">{action}</div> : null}
    </div>
  );
}
