// Liveness probe for container platforms (Docker HEALTHCHECK, Cloud Run startup probe), and the
// build's commit, so a deploy job can tell the new build from the one still serving.
// Static: answering it never touches the backend, so a slow API cannot restart the web tier.
export const dynamic = "force-static";

/** The commit this build was made from: Vercel names it at build time; other hosts may not. */
export const REVISION: string | null =
  process.env.VERCEL_GIT_COMMIT_SHA || process.env.NEXT_PUBLIC_REVISION || null;

export function GET(): Response {
  return Response.json(
    { status: "ok", revision: REVISION },
    { headers: { "Cache-Control": "no-store" } },
  );
}
