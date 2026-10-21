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
 * life. Results always belong to ``submitted``: none are returned while its search is on the way,
 * so a row from an earlier query can never be picked. A failed search is not kept; raising
 * ``attempt`` tries it again.
 */
export function useGeocodeSearch(query: string, submitted: string, attempt = 0): State {
  const trimmed = query.trim();
  const coords = useMemo(() => (trimmed ? parseCoords(trimmed) : null), [trimmed]);
  const outOfRange = Boolean(trimmed) && !coords && looksLikeCoords(trimmed);
  const target = submitted.trim();
  const [remote, setRemote] = useState<{
    query: string;
    attempt: number;
    results: GeocodeResult[];
    error: string | null;
  }>({ query: "", attempt: 0, results: [], error: null });

  useEffect(() => {
    if (!target || looksLikeCoords(target) || answers.has(target)) return;
    const controller = new AbortController();
    const wait = Math.max(0, lastRequestAt + MIN_GAP_MS - Date.now());
    const timer = setTimeout(async () => {
      lastRequestAt = Date.now();
      try {
        const results = await geocode(target, controller.signal);
        answers.set(target, results);
        setRemote({ query: target, attempt, results, error: null });
      } catch (err) {
        if ((err as Error).name === "AbortError") return;
        setRemote({ query: target, attempt, results: [], error: (err as Error).message });
      }
    }, wait);
    return () => {
      controller.abort();
      clearTimeout(timer);
    };
  }, [target, attempt]);

  if (!trimmed) return EMPTY;
  if (coords) return { ...EMPTY, coords };
  if (outOfRange) return { ...EMPTY, outOfRange: true };
  if (!target) return EMPTY;
  const cached = answers.get(target);
  if (cached) return { ...EMPTY, results: cached };
  const answered = remote.query === target && remote.attempt === attempt;
  return answered
    ? { ...EMPTY, results: remote.results, error: remote.error }
    : { ...EMPTY, loading: true };
}

/** For tests: forget cached answers and the request clock. */
export function resetGeocodeCache(): void {
  answers.clear();
  lastRequestAt = 0;
}
