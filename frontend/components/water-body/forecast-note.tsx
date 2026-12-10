"use client";

import { useQuery } from "@tanstack/react-query";

import { api } from "@/lib/api-client";
import type { WaterBodyForecast } from "@/lib/api-types";
import { queryKeys } from "@/lib/query-keys";

/** The sentence a reader gets where a forecast might be expected: the API's statement, which
 *  carries the guess and its measured reliability together, or nothing before a look exists. */
export function forecastText(f: WaterBodyForecast | null | undefined): string | null {
  if (!f || !f.latest) return null;
  return f.statement;
}

/** Under a water body's latest look: what next week is likely to be, with how often that was right. */
export function ForecastNote({ id }: { id: string }) {
  const forecast = useQuery({
    queryKey: queryKeys.forecast(id),
    queryFn: () => api.forecast(id),
    staleTime: 60 * 1000,
    retry: 1,
  });
  const text = forecastText(forecast.data);
  if (!text) return null;
  return <p className="text-xs text-muted-foreground">{text}</p>;
}
