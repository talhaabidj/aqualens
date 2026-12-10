import { NextResponse, type NextRequest } from "next/server";

import { env } from "@/lib/env";

/**
 * Pages for an assessment, a water body or a release that does not exist answer a real 404 (the
 * site's not-found page), decided before rendering starts: once a page streams, its status is
 * already 200. The lookups are the API's smallest answers for an id; an API that cannot be reached
 * lets the page through, and the page shows its own "could not be reached" state.
 */

// The server may reach the API at another address than the browser (a private network, or a test
// stack): API_INTERNAL_URL, read at run time, else the public one.
const API = process.env.API_INTERNAL_URL || env.NEXT_PUBLIC_API_URL;
const RELEASES_TTL_MS = 5 * 60_000;
let releases: { at: number; versions: Set<string> } | null = null;

async function status(path: string): Promise<number | null> {
  try {
    const response = await fetch(`${API}${path}`, {
      headers: { accept: "application/json" },
      signal: AbortSignal.timeout(3000),
      cache: "no-store",
    });
    return response.status;
  } catch {
    return null;
  }
}

/** Release versions with a ledger, from /verified (cached: ledgers change once a day at most). */
async function knownReleases(): Promise<Set<string> | null> {
  if (releases && Date.now() - releases.at < RELEASES_TTL_MS) return releases.versions;
  try {
    const response = await fetch(`${API}/api/v1/verified`, {
      signal: AbortSignal.timeout(3000),
      cache: "no-store",
    });
    if (!response.ok) return null;
    const body = (await response.json()) as { approvals?: Array<{ version: string }> };
    releases = { at: Date.now(), versions: new Set((body.approvals ?? []).map((a) => a.version)) };
    return releases.versions;
  } catch {
    return null;
  }
}

async function exists(pathname: string): Promise<boolean> {
  const [, section, id, version] = pathname.split("/");
  if (section === "sessions" && id) {
    // /risk is 404 only for an unknown or malformed id: a run that is still processing or failed
    // answers 200 with null (backend test_the_risk_of_a_run_with_no_score_yet_is_null_not_404).
    const code = await status(`/api/v1/sessions/${encodeURIComponent(id)}/risk`);
    return code !== 404 && code !== 422;
  }
  if (section === "water-bodies" && id) {
    const code = await status(`/api/v1/water-bodies/${encodeURIComponent(id)}`);
    return code !== 404 && code !== 422;
  }
  if (section === "verified" && id === "releases" && version) {
    const known = await knownReleases();
    return known === null || known.has(version);
  }
  return true;
}

export async function proxy(request: NextRequest) {
  // A status matters only to a page load. Client navigations and link prefetches (React Server
  // Components requests) show the page's own not-found state, so they skip the lookup: a list of
  // lakes would otherwise cost one API call per prefetched link.
  if (request.headers.has("rsc") || request.headers.has("next-router-prefetch")) {
    return NextResponse.next();
  }
  if (await exists(request.nextUrl.pathname)) return NextResponse.next();
  // An address no route matches renders app/not-found.tsx with a 404 status.
  return NextResponse.rewrite(new URL("/_missing", request.url), { status: 404 });
}

export const config = {
  matcher: ["/sessions/:id/:path*", "/water-bodies/:id/:path*", "/verified/releases/:version"],
};
