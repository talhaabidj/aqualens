"use client";

import { useQuery } from "@tanstack/react-query";
import { Bell, BellOff, BellRing } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import { api } from "@/lib/api-client";
import type { UUID } from "@/lib/api-types";
import { queryKeys } from "@/lib/query-keys";
import { registerServiceWorker } from "@/lib/service-worker";
import { useHydrated } from "@/hooks/use-hydrated";

const STORE = "aqualens-watched";
type State = "checking" | "off" | "on" | "busy" | "denied" | "unsupported";

/** The water bodies this browser watches by push, as the button remembers them. */
export function watched(): string[] {
  try {
    return JSON.parse(localStorage.getItem(STORE) ?? "[]") as string[];
  } catch {
    return [];
  }
}

/** Fired on `window` whenever the remembered set changes, so a list of watches can refresh. */
export const WATCHES_CHANGED = "aqualens:watches-changed";

function remember(id: UUID, on: boolean) {
  try {
    const ids = new Set(watched());
    if (on) ids.add(id);
    else ids.delete(id);
    localStorage.setItem(STORE, JSON.stringify([...ids]));
  } catch {
    // Storage blocked: watching still works server-side, the button just forgets its state.
  }
  window.dispatchEvent(new Event(WATCHES_CHANGED));
}

/** Browsers want the VAPID key as raw bytes. */
function keyBytes(base64url: string): Uint8Array<ArrayBuffer> {
  const padded = base64url
    .replace(/-/g, "+")
    .replace(/_/g, "/")
    .padEnd(Math.ceil(base64url.length / 4) * 4, "=");
  const raw = atob(padded);
  const bytes = new Uint8Array(new ArrayBuffer(raw.length));
  for (let i = 0; i < raw.length; i++) bytes[i] = raw.charCodeAt(i);
  return bytes;
}

function pushSupported(): boolean {
  return typeof window !== "undefined" && "serviceWorker" in navigator && "PushManager" in window;
}

/**
 * Watch a water body: a browser notification when its risk level changes, or when a science fix
 * restates its latest assessment. No account or email; unsubscribe any time.
 */
export function WatchButton({ waterBodyId }: { waterBodyId: UUID }) {
  const config = useQuery({
    queryKey: queryKeys.watchConfig,
    queryFn: api.getWatchConfig,
    staleTime: Infinity,
  });
  const hydrated = useHydrated();
  // What the browser says (after hydration), until this button changes it for this water body.
  const [changed, setChanged] = useState<{ id: UUID; state: State } | null>(null);
  const browserState: State = !hydrated
    ? "checking"
    : !pushSupported()
      ? "unsupported"
      : Notification.permission === "denied"
        ? "denied"
        : watched().includes(waterBodyId)
          ? "on"
          : "off";
  const state = changed?.id === waterBodyId ? changed.state : browserState;
  const setState = (next: State) => setChanged({ id: waterBodyId, state: next });

  if (
    !config.data?.enabled ||
    !config.data.public_key ||
    state === "unsupported" ||
    state === "checking"
  ) {
    return null;
  }

  async function subscription(publicKey: string) {
    const registration = await registerServiceWorker();
    await navigator.serviceWorker.ready;
    return (
      (await registration.pushManager.getSubscription()) ??
      (await registration.pushManager.subscribe({
        userVisibleOnly: true,
        applicationServerKey: keyBytes(publicKey),
      }))
    );
  }

  async function toggle() {
    const publicKey = config.data?.public_key;
    if (!publicKey) return;
    const turningOn = state !== "on";
    setState("busy");
    try {
      if (turningOn) {
        if ((await Notification.requestPermission()) !== "granted") return setState("denied");
        const sub = await subscription(publicKey);
        await api.watchWaterBody(waterBodyId, sub.toJSON());
        remember(waterBodyId, true);
        setState("on");
        toast.success("Watching this lake", {
          description: "You'll get an alert when its risk level changes.",
        });
      } else {
        const sub = await (
          await navigator.serviceWorker.getRegistration()
        )?.pushManager.getSubscription();
        if (sub) await api.unwatchWaterBody(waterBodyId, sub.endpoint);
        remember(waterBodyId, false);
        setState("off");
      }
    } catch (error) {
      setState(turningOn ? "off" : "on");
      toast.error("Could not change alerts", {
        description: error instanceof Error ? error.message : undefined,
      });
    }
  }

  if (state === "denied") {
    return (
      <Button
        variant="outline"
        size="sm"
        disabled
        title="Notifications are blocked for this site in your browser settings"
      >
        <BellOff className="size-3.5" /> Alerts blocked
      </Button>
    );
  }
  const on = state === "on";
  return (
    <Button
      variant={on ? "secondary" : "outline"}
      size="sm"
      onClick={toggle}
      disabled={state === "busy"}
      aria-pressed={on}
    >
      {on ? <BellRing className="size-3.5" /> : <Bell className="size-3.5" />}
      {on ? "Watching" : "Watch this lake"}
    </Button>
  );
}
