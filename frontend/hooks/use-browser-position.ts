"use client";

import { useCallback, useEffect, useState } from "react";

export type BrowserPosition =
  | { kind: "unknown" } // not asked yet (or the browser has no Permissions API)
  | { kind: "locating" }
  | { kind: "found"; lat: number; lon: number }
  | { kind: "denied" } // the browser blocks location for this site: asking again cannot help
  | { kind: "unavailable" }; // no position this time (a timeout, a dismissed prompt): try again

/**
 * The visitor's position, from the browser's Geolocation API. It never prompts on its own: when
 * the visitor has already allowed this site, the position is read at once; otherwise ``locate``
 * asks, on a click. The position stays in the browser.
 */
export function useBrowserPosition(): { position: BrowserPosition; locate: () => void } {
  const [position, setPosition] = useState<BrowserPosition>({ kind: "unknown" });

  const locate = useCallback(() => {
    if (typeof navigator === "undefined" || !("geolocation" in navigator)) {
      setPosition({ kind: "unavailable" });
      return;
    }
    setPosition({ kind: "locating" });
    navigator.geolocation.getCurrentPosition(
      (pos) => setPosition({ kind: "found", lat: pos.coords.latitude, lon: pos.coords.longitude }),
      (err) => {
        // Chrome reports a dismissed prompt as PERMISSION_DENIED too: only a permission that is
        // really "denied" means blocked; anything else can be tried again.
        if (err.code !== err.PERMISSION_DENIED) {
          setPosition({ kind: "unavailable" });
          return;
        }
        const permissions = navigator.permissions;
        if (!permissions) {
          setPosition({ kind: "denied" });
          return;
        }
        permissions
          .query({ name: "geolocation" })
          .then((status) =>
            setPosition({ kind: status.state === "denied" ? "denied" : "unavailable" }),
          )
          .catch(() => setPosition({ kind: "denied" }));
      },
      { maximumAge: 600_000, timeout: 15_000 },
    );
  }, []);

  useEffect(() => {
    let cancelled = false;
    const permissions = typeof navigator !== "undefined" ? navigator.permissions : undefined;
    permissions
      ?.query({ name: "geolocation" })
      .then((status) => {
        if (cancelled) return;
        if (status.state === "granted") locate();
        else if (status.state === "denied") setPosition({ kind: "denied" });
      })
      .catch(() => undefined); // no Permissions API: wait for a click
    return () => {
      cancelled = true;
    };
  }, [locate]);

  return { position, locate };
}
