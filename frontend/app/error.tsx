"use client";

import { useEffect } from "react";

import { ArtError } from "@/components/art/illustrations";
import { Button } from "@/components/ui/button";
import { Logo } from "@/components/chrome/logo";

export default function GlobalError({
  error,
  reset,
}: {
  error: Error & { digest?: string };
  reset: () => void;
}) {
  useEffect(() => {
    // Surface to client-side telemetry if present; otherwise console.
    console.error("AquaLens client error", error);
  }, [error]);

  return (
    <main className="grid min-h-screen place-items-center px-6">
      <div className="flex max-w-md flex-col items-center gap-5 text-center">
        <Logo className="justify-center" />
        <ArtError className="w-56" />
        <h1 className="text-3xl font-semibold tracking-tight">
          Something went wrong on this page.
        </h1>
        <p className="text-muted-foreground">
          Your data is safe. Try again; if it keeps happening, go back to the overview.
        </p>
        {error.digest ? (
          <p className="font-mono text-xs text-muted-foreground">Reference {error.digest}</p>
        ) : null}
        <div className="flex flex-wrap items-center justify-center gap-2">
          <Button onClick={() => reset()}>Try again</Button>
          <Button asChild variant="outline">
            <a href="/dashboard">Back to the overview</a>
          </Button>
        </div>
      </div>
    </main>
  );
}
