"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { SectionCard } from "@/components/app/section-card";
import { GlyphAlert } from "@/components/art/glyphs";
import { WATCHES_CHANGED, WatchButton, watched } from "@/components/water-body/watch-button";
import { useWaterBodies } from "@/hooks/use-water-bodies";
import type { WaterBody } from "@/lib/api-types";
import { waterBodyTitle } from "@/lib/location";

/** "2 lakes alert this browser", or that none does. */
export function watchesLead(n: number): string {
  if (n === 0) return "No lake alerts this browser yet.";
  return `${n} ${n === 1 ? "lake alerts" : "lakes alert"} this browser when its risk level changes.`;
}

/**
 * The card from the ids this browser remembers and the water bodies they name. While the lake
 * list is still loading, or failed, a browser that watches lakes is never told it watches none.
 */
export function MyWatchesCardView({
  ids,
  waterBodies,
  loading = false,
  error = false,
}: {
  ids: string[];
  waterBodies: WaterBody[] | undefined;
  loading?: boolean;
  error?: boolean;
}) {
  const rows = ids
    .map((id) => waterBodies?.find((w) => w.id === id))
    .filter((w): w is WaterBody => Boolean(w));
  const unresolved = ids.length > 0 && waterBodies === undefined;
  const lead = unresolved
    ? error
      ? `${ids.length} ${ids.length === 1 ? "lake alerts" : "lakes alert"} this browser; their names could not be loaded.`
      : "Loading the lakes this browser watches"
    : watchesLead(rows.length);
  return (
    <SectionCard id="watches-heading" glyph={GlyphAlert} title="Lakes you watch" lead={lead}>
      {unresolved ? (
        <p className="text-sm text-muted-foreground" role="status" aria-busy={loading && !error}>
          {error
            ? "The lake list could not be loaded right now. The alerts themselves are unaffected."
            : "One moment."}
        </p>
      ) : rows.length ? (
        <ul className="divide-y divide-border">
          {rows.map((w) => (
            <li
              key={w.id}
              className="flex items-center justify-between gap-3 py-3 first:pt-0 last:pb-0"
            >
              <Link
                href={`/water-bodies/${w.id}`}
                className="text-sm underline-offset-4 hover:underline"
              >
                {waterBodyTitle(w)}
              </Link>
              <WatchButton waterBodyId={w.id} />
            </li>
          ))}
        </ul>
      ) : (
        <p className="text-sm text-muted-foreground">
          Open a lake and press <span className="font-medium">Watch</span> to get a browser alert
          when its satellite risk level changes. Alerts are per browser and need no account.
        </p>
      )}
      <p className="mt-4 text-xs text-muted-foreground">
        Email alerts are managed from the emails themselves: every one carries a link to every lake
        the address watches, and a one-click stop.
      </p>
    </SectionCard>
  );
}

/** The ids this browser watches, refreshed whenever a watch button changes them. */
export function useWatchedIds(): string[] {
  const [ids, setIds] = useState<string[]>([]);
  useEffect(() => {
    const refresh = () => setIds(watched());
    refresh();
    window.addEventListener(WATCHES_CHANGED, refresh);
    window.addEventListener("storage", refresh);
    return () => {
      window.removeEventListener(WATCHES_CHANGED, refresh);
      window.removeEventListener("storage", refresh);
    };
  }, []);
  return ids;
}

/** The lakes this browser watches by push, read from the button's own memory. */
export function MyWatchesCard() {
  const ids = useWatchedIds();
  const waterBodies = useWaterBodies();
  return (
    <MyWatchesCardView
      ids={ids}
      waterBodies={waterBodies.data}
      loading={waterBodies.isPending}
      error={waterBodies.isError}
    />
  );
}
