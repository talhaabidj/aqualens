"use client";

import { useEffect, useMemo, useState } from "react";

import { geocode, parseCoords, type GeocodeResult } from "@/lib/geocode";

type State = {
  results: GeocodeResult[];
  coords: { lat: number; lng: number } | null;
  loading: boolean;
  error: string | null;
};

const EMPTY: State = { results: [], coords: null, loading: false, error: null };

/**
 * Debounced place + coordinate search.
 *
 * Detects pure decimal coordinate input ("45.987, 9.252") synchronously
 * and skips the network call. Otherwise debounces 350 ms and queries
 * Nominatim. Aborts in-flight requests when the query changes.
 */
export function useGeocodeSearch(query: string): State {
  const trimmed = query.trim();
  const coords = useMemo(() => (trimmed ? parseCoords(trimmed) : null), [trimmed]);
  // The last network answer, with the query it answers: anything else is derived below.
  const [remote, setRemote] = useState<{
    query: string;
    results: GeocodeResult[];
    error: string | null;
  }>({ query: "", results: [], error: null });

  useEffect(() => {
    if (!trimmed || coords) return;
    const controller = new AbortController();
    const timeout = setTimeout(async () => {
      try {
        const results = await geocode(trimmed, controller.signal);
        setRemote({ query: trimmed, results, error: null });
      } catch (err) {
        if ((err as Error).name === "AbortError") return;
        setRemote({ query: trimmed, results: [], error: (err as Error).message });
      }
    }, 350);

    return () => {
      controller.abort();
      clearTimeout(timeout);
    };
  }, [trimmed, coords]);

  if (!trimmed) return EMPTY;
  if (coords) return { results: [], coords, loading: false, error: null };
  const answered = remote.query === trimmed;
  return {
    // While a new query is on its way, keep showing the previous results (as before).
    results: remote.results,
    coords: null,
    loading: !answered,
    error: answered ? remote.error : null,
  };
}
