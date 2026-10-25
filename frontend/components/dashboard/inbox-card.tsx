"use client";

import { useQuery } from "@tanstack/react-query";
import { ArrowUpRight } from "lucide-react";

import { SectionCard } from "@/components/app/section-card";
import { GlyphApproval } from "@/components/art/glyphs";
import { FadeIn } from "@/components/motion/fade-in";
import { utcWhen } from "@/components/verified/lifecycle-view";
import { useMounted } from "@/hooks/use-mounted";
import { api, BackendError } from "@/lib/api-client";
import type { LifecycleInboxItem } from "@/lib/api-types";
import { getOperatorKey } from "@/lib/operator-key";
import { queryKeys } from "@/lib/query-keys";

/** "3 items wait for a go-ahead", or that nothing does. */
export function inboxLead(n: number): string {
  if (n === 0) return "Nothing waits for a go-ahead right now.";
  return `${n} ${n === 1 ? "item waits" : "items wait"} for a go-ahead.`;
}

/** The card from a loaded inbox; the dashboard's component fetches it. */
export function InboxCardView({
  items,
  url,
  updatedAt,
}: {
  items: LifecycleInboxItem[];
  url: string | null;
  updatedAt: string | null;
}) {
  return (
    <FadeIn>
      <SectionCard
        id="inbox-heading"
        glyph={GlyphApproval}
        title="What waits for a person"
        lead={inboxLead(items.length)}
        action={
          url ? (
            <a
              href={url}
              target="_blank"
              rel="noreferrer noopener"
              className="inline-flex items-center gap-1 text-sm text-primary underline-offset-4 hover:underline"
            >
              Inbox on GitLab <ArrowUpRight className="size-3.5" aria-hidden />
            </a>
          ) : undefined
        }
      >
        {items.length ? (
          <ul className="divide-y divide-border text-sm">
            {items.map((item) => (
              <li key={`${item.ref}-${item.title}`} className="py-3 first:pt-0 last:pb-0">
                <p>
                  <span className="text-muted-foreground">{item.kind} · </span>
                  {item.url ? (
                    <a
                      href={item.url}
                      target="_blank"
                      rel="noreferrer noopener"
                      className="font-medium text-primary underline-offset-4 hover:underline"
                    >
                      {item.ref}
                    </a>
                  ) : (
                    <span className="font-medium">{item.ref}</span>
                  )}{" "}
                  {item.title}
                </p>
                <p className="mt-0.5 text-xs text-muted-foreground">Next: {item.next}</p>
              </li>
            ))}
          </ul>
        ) : null}
        {updatedAt ? (
          <p className="mt-3 text-xs text-muted-foreground">
            From the go-ahead inbox, refreshed {utcWhen(updatedAt)}.
          </p>
        ) : null}
      </SectionCard>
    </FadeIn>
  );
}

/**
 * For the person who runs this deployment: what waits for a go-ahead, from the daily lifecycle
 * report. Shown only when the operator key is in this browser; visitors have nothing to decide.
 * Nothing is rendered until the report has loaded, or when it has not been built yet.
 */
export function InboxCard() {
  const mounted = useMounted();
  const operator = mounted && Boolean(getOperatorKey());
  const query = useQuery({
    queryKey: queryKeys.lifecycle,
    queryFn: api.getLifecycle,
    staleTime: 5 * 60 * 1000,
    enabled: operator,
    retry: (count, error) => !(error instanceof BackendError && error.status === 503) && count < 1,
  });
  if (!operator || !query.data) return null;
  return (
    <InboxCardView
      items={query.data.inbox.items}
      url={query.data.inbox.url}
      updatedAt={query.data.inbox.updated_at}
    />
  );
}
