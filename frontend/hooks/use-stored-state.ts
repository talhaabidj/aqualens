import { useCallback, useMemo, useSyncExternalStore } from "react";

const listeners = new Set<() => void>();
// Values for this page view when localStorage is blocked, so a setting still changes.
const memory = new Map<string, string>();

function subscribe(listener: () => void) {
  listeners.add(listener);
  window.addEventListener("storage", listener); // other tabs
  return () => {
    listeners.delete(listener);
    window.removeEventListener("storage", listener);
  };
}

function read(key: string): string | null {
  // A value kept in memory is newer than storage: it exists only because a write to storage failed.
  const kept = memory.get(key);
  if (kept !== undefined) return kept;
  try {
    return window.localStorage.getItem(key);
  } catch {
    return null; // storage blocked
  }
}

/**
 * State kept in localStorage, read through useSyncExternalStore: the server and the first client
 * render use ``defaults`` (no hydration mismatch), then the stored value; a change in another tab
 * shows up here too. ``parse`` turns the stored string into a value and must not throw.
 */
export function useStoredState<T>(
  key: string,
  defaults: T,
  parse: (raw: string) => T,
): [T, (update: T | ((current: T) => T)) => void] {
  const raw = useSyncExternalStore(
    subscribe,
    () => read(key),
    () => null,
  );
  const value = useMemo(() => (raw === null ? defaults : parse(raw)), [raw, defaults, parse]);
  const setValue = useCallback(
    (update: T | ((current: T) => T)) => {
      const current = (() => {
        const stored = read(key);
        return stored === null ? defaults : parse(stored);
      })();
      const next = typeof update === "function" ? (update as (c: T) => T)(current) : update;
      const json = JSON.stringify(next);
      try {
        window.localStorage.setItem(key, json);
        memory.delete(key); // storage works again: it holds the newest value
      } catch {
        memory.set(key, json); // storage blocked: the change lasts for this page view only
      }
      listeners.forEach((listener) => listener());
    },
    [key, defaults, parse],
  );
  return [value, setValue];
}
