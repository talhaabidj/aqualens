"use client";

/**
 * Snap a tapped point to the outline of its water body.
 *
 * Backed by JRC Global Surface Water, which is a static 1984-2020 record, so answers never go
 * stale: cached for the session and never refetched. A 404 resolves to ``null`` (no mapped
 * water nearby), letting the caller fall back to a circle AOI without treating it as an error.
 */
import { useQuery } from "@tanstack/react-query";

import { api } from "@/lib/api-client";
import { queryKeys } from "@/lib/query-keys";

export function useWaterSnap(point: { lng: number; lat: number } | null) {
  return useQuery({
    queryKey: point ? queryKeys.waterSnap(point.lng, point.lat) : ["surface-water", "snap", "none"],
    queryFn: ({ signal }) => api.snapToWater(point!.lng, point!.lat, { signal }),
    enabled: point !== null,
    staleTime: Infinity,
    gcTime: 60 * 60 * 1000,
    retry: 1,
  });
}
