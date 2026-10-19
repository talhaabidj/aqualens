import { ArrowLeft } from "lucide-react";
import Link from "next/link";
import type { ComponentType, ReactNode } from "react";

/**
 * The top of every app page: an optional way back, the page's glyph, its title, one line on what
 * it is for, and its actions.
 */
export function PageHeader({
  glyph: Glyph,
  title,
  lead,
  actions,
  back,
}: {
  glyph?: ComponentType<{ className?: string }>;
  title: ReactNode;
  lead?: ReactNode;
  actions?: ReactNode;
  back?: { href: string; label: string };
}) {
  return (
    <header className="flex flex-wrap items-end justify-between gap-4">
      <div className="min-w-0">
        {back ? (
          <Link
            href={back.href}
            className="mb-3 inline-flex items-center gap-1 eyebrow transition-colors hover:text-foreground"
          >
            <ArrowLeft className="size-3.5" aria-hidden /> {back.label}
          </Link>
        ) : null}
        <div className="group flex items-center gap-4">
          {Glyph ? <Glyph className="size-14 max-sm:size-12" /> : null}
          <div className="min-w-0">
            <h1 className="text-3xl font-semibold tracking-tight text-balance sm:text-4xl">
              {title}
            </h1>
            {lead ? <p className="mt-1 max-w-2xl text-muted-foreground">{lead}</p> : null}
          </div>
        </div>
      </div>
      {actions ? <div className="flex flex-wrap items-center gap-2">{actions}</div> : null}
    </header>
  );
}
