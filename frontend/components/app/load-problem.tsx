"use client";

import Link from "next/link";
import { RefreshCw } from "lucide-react";

import { ArtNotFound, ArtOffline } from "@/components/art/illustrations";
import { Button } from "@/components/ui/button";
import { EmptyState } from "@/components/ui/empty-state";
import { BackendError } from "@/lib/api-client";

/** The API said this does not exist (404), or the id in the address is not one (422). */
export function isNotFound(error: unknown): boolean {
  return error instanceof BackendError && (error.status === 404 || error.status === 422);
}

/**
 * What a page shows when its data did not load: "not found" with a way back, or "could not
 * reach the service" with a retry. Never an empty list or an endless skeleton, which would look
 * like an empty account or a slow page.
 */
export function LoadProblem({
  error,
  what,
  back,
  onRetry,
  className,
}: {
  error: unknown;
  /** "assessment", "water body"… */
  what: string;
  /** Where "not found" sends the person, e.g. { href: "/sessions", label: "All assessments" }. */
  back?: { href: string; label: string };
  onRetry?: () => void;
  className?: string;
}) {
  if (isNotFound(error)) {
    return (
      <EmptyState
        className={className}
        art={<ArtNotFound className="w-44" />}
        title={`This ${what} does not exist`}
        body="It may have been removed, or the link has a typo."
        action={
          back ? (
            <Button asChild variant="outline">
              <Link href={back.href}>{back.label}</Link>
            </Button>
          ) : null
        }
      />
    );
  }
  return (
    <EmptyState
      className={className}
      art={<ArtOffline className="w-44" />}
      title="AquaLens could not be reached"
      body={`The ${what} did not load: the service did not answer. Check your connection, then try again.`}
      action={
        onRetry ? (
          <Button onClick={onRetry}>
            <RefreshCw className="size-4" aria-hidden /> Try again
          </Button>
        ) : null
      }
    />
  );
}
