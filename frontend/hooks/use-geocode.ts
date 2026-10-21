"use client";

import { useEffect, useMemo, useState } from "react";

import { geocode, looksLikeCoords, parseCoords, type GeocodeResult } from "@/lib/geocode";

type State = {
  results: GeocodeResult[];
  coords: { lat: number; lng: number } | null;
  /** Typed as coordinates but outside -90..90 / -180..180. */
  outOfRange: boolean;
  loading: boolean;
  error: string | null;
};

const EMPTY: State = { results: [], coords: null, outOfRange: false, loading: false, error: null };
const MIN_GAP_MS = 1000; // Nominatim allows one request a second
const answers = new Map<string, GeocodeResult[]>();
let lastRequestAt = 0;

/**
 * Coordinates are read as they are typed; a place search runs only for ``submitted`` (the query
 * the person pressed Enter on), at most once a second, and each answer is kept for the page's
 * life. The previous results stay on screen while a new search is on its way.
 */
export function useGeocodeSearch(query: string, submitted: string): State {
  const trimmed = query.trim();
  const coords = useMemo(() => (trimmed ? parseCoords(trimmed) : null), [trimmed]);
  const outOfRange = Boolean(trimmed) && !coords && looksLikeCoords(trimmed);
  const target = submitted.trim();
  const [remote, setRemote] = useState<{
    query: string;
    results: GeocodeResult[];
    error: string | null;
  }>({ query: "", results: [], error: null });

  useEffect(() => {
    if (!target || looksLikeCoords(target) || answers.has(target)) return;
    const controller = new AbortController();
    const wait = Math.max(0, lastRequestAt + MIN_GAP_MS - Date.now());
    const timer = setTimeout(async () => {
      lastRequestAt = Date.now();
      try {
        const results = await geocode(target, controller.signal);
        answers.set(target, results);
        setRemote({ query: target, results, error: null });
      } catch (err) {
        if ((err as Error).name === "AbortError") return;
        setRemote({ query: target, results: [], error: (err as Error).message });
      }
    }, wait);
    return () => {
      controller.abort();
      clearTimeout(timer);
    };
  }, [target]);

  if (!trimmed) return EMPTY;
  if (coords) return { ...EMPTY, coords };
  if (outOfRange) return { ...EMPTY, outOfRange: true };
  if (!target) return EMPTY;
  const cached = answers.get(target);
  if (cached) return { ...EMPTY, results: cached };
  const answered = remote.query === target;
  return {
    ...EMPTY,
    results: remote.results,
    loading: !answered,
    error: answered ? remote.error : null,
  };
}

/** For tests: forget cached answers and the request clock. */
export function resetGeocodeCache(): void {
  answers.clear();
  lastRequestAt = 0;
}
