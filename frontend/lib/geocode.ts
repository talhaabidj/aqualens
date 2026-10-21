/**
 * Place + coordinate search backed by OpenStreetMap Nominatim.
 *
 * The browser calls `nominatim.openstreetmap.org` directly, within its usage policy
 * (https://operations.osmfoundation.org/policies/nominatim/): no autocomplete (a search runs
 * when the person presses Enter), at most one request a second, answers cached, and the
 * browser's languages sent so names come back in the person's language.
 */

const NOMINATIM_URL = "https://nominatim.openstreetmap.org/search";

export type GeocodeResult = {
  id: string;
  displayName: string;
  shortName: string;
  category: string;
  type: string;
  lat: number;
  lng: number;
  importance: number;
};

type NominatimItem = {
  place_id: number;
  display_name: string;
  name?: string;
  lat: string;
  lon: string;
  class: string;
  type: string;
  importance: number;
};

export async function geocode(query: string, signal?: AbortSignal): Promise<GeocodeResult[]> {
  const trimmed = query.trim();
  if (!trimmed) return [];

  const url = new URL(NOMINATIM_URL);
  url.searchParams.set("q", trimmed);
  url.searchParams.set("format", "json");
  url.searchParams.set("limit", "8");
  url.searchParams.set("addressdetails", "0");
  url.searchParams.set("dedupe", "1");

  const response = await fetch(url.toString(), {
    signal,
    headers: { Accept: "application/json", "Accept-Language": browserLanguages() },
  });
  if (!response.ok) {
    throw new Error(`Nominatim ${response.status}`);
  }
  const data = (await response.json()) as NominatimItem[];

  return data.map((item) => {
    const display = item.display_name;
    return {
      id: String(item.place_id),
      displayName: display,
      shortName: item.name ?? display.split(",")[0]!.trim(),
      category: item.class,
      type: item.type,
      lat: Number(item.lat),
      lng: Number(item.lon),
      importance: item.importance,
    };
  });
}

/** The browser's languages for Accept-Language, English when it says nothing. */
function browserLanguages(): string {
  const languages = typeof navigator !== "undefined" ? navigator.languages : undefined;
  return languages?.length ? languages.join(",") : "en";
}

/** Match `lat, lng` or `lat lng` decimal degrees. */
const COORD_REGEX = /^\s*(-?\d{1,3}(?:\.\d+)?)[\s,]+\s*(-?\d{1,3}(?:\.\d+)?)\s*$/;

/** Two numbers, as if coordinates: never sent to the geocoder, even when out of range. */
export function looksLikeCoords(input: string): boolean {
  return COORD_REGEX.test(input);
}

export function parseCoords(input: string): { lat: number; lng: number } | null {
  const match = COORD_REGEX.exec(input);
  if (!match) return null;
  const lat = Number(match[1]);
  const lng = Number(match[2]);
  if (!Number.isFinite(lat) || !Number.isFinite(lng)) return null;
  if (lat < -90 || lat > 90 || lng < -180 || lng > 180) return null;
  return { lat, lng };
}
