// Liveness probe for container platforms (Docker HEALTHCHECK, Cloud Run startup probe).
// Static: answering it never touches the backend, so a slow API cannot restart the web tier.
export const dynamic = "force-static";

export function GET(): Response {
  return Response.json({ status: "ok" }, { headers: { "Cache-Control": "no-store" } });
}
