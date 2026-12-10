"use client";

import { useEffect, useState } from "react";

import { ownerHeaders } from "@/lib/api-client";
import { env } from "@/lib/env";

export function FieldPhoto({ url }: { url: string }) {
  const [src, setSrc] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    let objectUrl = "";
    setSrc(null);
    const load = async () => {
      try {
        const response = await fetch(`${env.NEXT_PUBLIC_API_URL}${url}`, {
          headers: ownerHeaders(),
        });
        if (cancelled || !response.ok) return;
        const blob = await response.blob();
        if (cancelled) return;
        objectUrl = URL.createObjectURL(blob);
        if (cancelled) {
          URL.revokeObjectURL(objectUrl);
          objectUrl = "";
          return;
        }
        setSrc(objectUrl);
      } catch {
        if (!cancelled) setSrc(null);
      }
    };
    void load();
    return () => {
      cancelled = true;
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [url]);

  if (!src) return null;
  return (
    // The bytes come from the authenticated API, not from a public URL.
    // eslint-disable-next-line @next/next/no-img-element
    <img
      src={src}
      alt="Field photo"
      className="mt-2 h-40 w-full rounded-md border border-border object-cover"
    />
  );
}
