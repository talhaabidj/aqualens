import type { ComponentType, ReactNode } from "react";

import { cn } from "@/lib/utils";

/**
 * A card section on an app page: glyph, title, one short lead and an optional action in the
 * header, then the content. One radius, border, shadow and padding everywhere.
 */
export function SectionCard({
  glyph: Glyph,
  title,
  lead,
  action,
  children,
  className,
  id,
}: {
  glyph?: ComponentType<{ className?: string }>;
  title: ReactNode;
  lead?: ReactNode;
  action?: ReactNode;
  children: ReactNode;
  className?: string;
  id?: string;
}) {
  return (
    <section
      aria-labelledby={id}
      className={cn("rounded-2xl border border-border bg-card p-5 shadow-elev-1 sm:p-6", className)}
    >
      <div className="group flex items-start justify-between gap-3">
        <div className="flex min-w-0 items-center gap-3">
          {Glyph ? <Glyph className="size-11" /> : null}
          <div className="min-w-0">
            <h2 id={id} className="text-lg font-semibold tracking-tight">
              {title}
            </h2>
            {lead ? <p className="text-sm text-muted-foreground">{lead}</p> : null}
          </div>
        </div>
        {action ? <div className="shrink-0">{action}</div> : null}
      </div>
      <div className="mt-5">{children}</div>
    </section>
  );
}
