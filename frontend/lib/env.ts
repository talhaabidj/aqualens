/**
 * The two public URLs the browser bundle needs, checked once at start. Plain code on purpose:
 * this module sits in every page's bundle, so a schema library here would be shipped to every
 * visitor for two defaults and two URL checks.
 */
function publicUrl(name: string, value: string | undefined, fallback: string): string {
  const candidate = value?.trim() || fallback;
  try {
    const parsed = new URL(candidate);
    if (parsed.protocol !== "http:" && parsed.protocol !== "https:") throw new Error("scheme");
  } catch {
    throw new Error(`${name} must be an http(s) URL, got "${candidate}"`);
  }
  return candidate;
}

export const env = {
  NEXT_PUBLIC_API_URL: publicUrl(
    "NEXT_PUBLIC_API_URL",
    process.env.NEXT_PUBLIC_API_URL,
    "http://localhost:8000",
  ),
  NEXT_PUBLIC_SITE_URL: publicUrl(
    "NEXT_PUBLIC_SITE_URL",
    process.env.NEXT_PUBLIC_SITE_URL,
    "http://localhost:3000",
  ),
};

export type ClientEnv = typeof env;
