"use client";

import { useEffect, useState } from "react";

import { cn } from "@/lib/utils";

/** Shown under a loading state that lasts: the API sleeps when idle, and its first answer can take up to a minute. */
export function WakingNote({ after = 5000, className }: { after?: number; className?: string }) {
  const [shown, setShown] = useState(false);
  useEffect(() => {
    const timer = setTimeout(() => setShown(true), after);
    return () => clearTimeout(timer);
  }, [after]);
  if (!shown) return null;
  return (
    <p role="status" className={cn("text-sm text-muted-foreground", className)}>
      The server is waking up. The first answer can take up to a minute.
    </p>
  );
}
