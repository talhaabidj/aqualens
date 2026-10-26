#!/usr/bin/env bash
# Deploy to the hosted layout (API on Render, web app on Vercel; deploy/hosted/README.md): ask
# both hosts to build main, wait until the API reports this commit and the web app answers, then
# run the production checks (deploy/gcp/verify.sh). Needs RENDER_DEPLOY_HOOK, VERCEL_DEPLOY_HOOK,
# PRODUCTION_API_URL, PRODUCTION_WEB_URL and CI_COMMIT_SHA.
set -euo pipefail
: "${RENDER_DEPLOY_HOOK:?}" "${VERCEL_DEPLOY_HOOK:?}" "${PRODUCTION_API_URL:?}" "${PRODUCTION_WEB_URL:?}"
sha=${CI_COMMIT_SHA:?}

# Both hosts build what they are pointed at, so the pipeline's commit must still be the head of
# main: Render is pinned to it (ref), Vercel has no such option and builds the branch head.
head=$(curl -sSf --max-time 30 "${CI_API_V4_URL:?}/projects/${CI_PROJECT_ID:?}/repository/branches/${CI_DEFAULT_BRANCH:-main}" \
  | python3 -c 'import json,sys; print(json.load(sys.stdin)["commit"]["id"])')
if [ "$head" != "$sha" ]; then
  echo "main has moved on to $head; start deploy-hosted from that commit's pipeline instead" >&2
  exit 1
fi
case "$RENDER_DEPLOY_HOOK" in *\?*) sep='&' ;; *) sep='?' ;; esac
render=$(curl -sSf --max-time 30 -X POST "${RENDER_DEPLOY_HOOK}${sep}ref=${sha}")
echo "Render deploy requested: $(python3 -c 'import json,sys; print(json.load(sys.stdin).get("deploy", {}).get("id", "?"))' <<<"$render")"
vercel=$(curl -sSf --max-time 30 -X POST "$VERCEL_DEPLOY_HOOK")
echo "Vercel deploy requested: $(python3 -c 'import json,sys; print(json.load(sys.stdin).get("job", {}).get("id", "?"))' <<<"$vercel")"

# The API: a Render build takes a few minutes, and a free instance adds a cold start.
for attempt in $(seq 1 60); do
  live=$(curl -sS --max-time 30 "$PRODUCTION_API_URL/api/v1/verified" 2>/dev/null \
    | python3 -c 'import json,sys; print(json.load(sys.stdin)["build"].get("revision") or "")' 2>/dev/null || true)
  if [ "$live" = "$sha" ]; then echo "API serves $sha"; break; fi
  if [ "$attempt" = 60 ]; then echo "the API did not come up with $sha within 20 minutes (serving ${live:-nothing})" >&2; exit 1; fi
  sleep 20
done
# The web app: the previous build keeps serving while Vercel builds, so wait until /healthz names
# this commit (the route carries VERCEL_GIT_COMMIT_SHA from the build).
for attempt in $(seq 1 30); do
  web=$(curl -sS --max-time 30 "$PRODUCTION_WEB_URL/healthz" 2>/dev/null \
    | python3 -c 'import json,sys; print(json.load(sys.stdin).get("revision") or "")' 2>/dev/null || true)
  if [ "$web" = "$sha" ]; then echo "web app serves $sha"; break; fi
  if [ "$attempt" = 30 ]; then echo "the web app did not come up with $sha within 10 minutes (serving ${web:-nothing})" >&2; exit 1; fi
  sleep 20
done
printf 'DEPLOY_URL=%s\nAPI_URL=%s\n' "$PRODUCTION_WEB_URL" "$PRODUCTION_API_URL" | tee deploy.env
API_URL=$PRODUCTION_API_URL DEPLOY_URL=$PRODUCTION_WEB_URL deploy/gcp/verify.sh
