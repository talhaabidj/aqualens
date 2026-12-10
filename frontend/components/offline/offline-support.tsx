"use client";

import { WifiOff } from "lucide-react";
import { useEffect, useState } from "react";

import { registerServiceWorker } from "@/lib/service-worker";

/**
 * Registers the service worker (production builds only: in development it would cache code
 * that is still changing) and shows a banner while the device is offline, or while AquaLens
 * cannot be reached and the worker is serving saved copies, so nobody mistakes the last saved
 * data for today's.
 */
export function OfflineSupport() {
  const [online, setOnline] = useState(true);
  const [savedCopy, setSavedCopy] = useState(false);

  useEffect(() => {
    if (process.env.NODE_ENV === "production" && "serviceWorker" in navigator) {
      registerServiceWorker().catch(() => undefined);
    }
    const update = () => setOnline(navigator.onLine);
    const onMessage = (event: MessageEvent) => {
      if (event.data?.type === "aqualens-saved-copy") setSavedCopy(true);
      if (event.data?.type === "aqualens-fresh") setSavedCopy(false);
    };
    update();
    window.addEventListener("online", update);
    window.addEventListener("offline", update);
    navigator.serviceWorker?.addEventListener("message", onMessage);
    return () => {
      window.removeEventListener("online", update);
      window.removeEventListener("offline", update);
      navigator.serviceWorker?.removeEventListener("message", onMessage);
    };
  }, []);

  if (online && !savedCopy) return null;
  return (
    <div
      role="status"
      className="fixed inset-x-0 bottom-0 z-50 flex items-center justify-center gap-2 border-t border-border bg-card px-4 py-2 text-sm"
    >
      <WifiOff className="size-4 text-muted-foreground" aria-hidden />
      {online
        ? "AquaLens cannot be reached: showing the last data this device saw."
        : "You are offline: showing the last data this device saw."}
    </div>
  );
}
