#!/usr/bin/env bash
# Deploy to the hosted layout (API on Render, web app on Vercel; deploy/hosted/README.md):
# - Render builds the pipeline's commit from its deploy hook (pinned with ref) when RENDER_DEPLOY_HOOK
#   is set; without it, start the deploy of that commit on Render's dashboard and the job waits;
# - the web app is built here and uploaded with the Vercel CLI (the GitLab project cannot be linked
#   to Vercel: that needs Maintainer on the project, which the hackathon group does not grant);
# then wait until the API reports this commit and the web app answers, and run the production
# checks (deploy/gcp/verify.sh). Needs VERCEL_TOKEN, VERCEL_TEAM,
# PRODUCTION_API_URL, PRODUCTION_WEB_URL and CI_COMMIT_SHA; node and python3 on the path.
set -euo pipefail
: "${VERCEL_TOKEN:?}" "${VERCEL_TEAM:?}" "${PRODUCTION_API_URL:?}" "${PRODUCTION_WEB_URL:?}"
sha=${CI_COMMIT_SHA:?}
VERCEL_CLI=${VERCEL_CLI:-vercel@65.2.0}
VERCEL_PROJECT=${VERCEL_PROJECT:-aqualens-hosted}

# Both hosts build what they are pointed at, so the pipeline's commit must still be the head of
# main: Render is pinned to it (ref); the Vercel upload is made from this checkout.
head=$(curl -sSf --max-time 30 "${CI_API_V4_URL:?}/projects/${CI_PROJECT_ID:?}/repository/branches/${CI_DEFAULT_BRANCH:-main}" \
  | python3 -c 'import json,sys; print(json.load(sys.stdin)["commit"]["id"])')
if [ "$head" != "$sha" ]; then
  echo "main has moved on to $head; start deploy-hosted from that commit's pipeline instead" >&2
  exit 1
fi
if [ -n "${RENDER_DEPLOY_HOOK:-}" ]; then
  case "$RENDER_DEPLOY_HOOK" in *\?*) sep='&' ;; *) sep='?' ;; esac
  render=$(curl -sSf --max-time 30 -X POST "${RENDER_DEPLOY_HOOK}${sep}ref=${sha}")
  echo "Render deploy requested: $(python3 -c 'import json,sys; print(json.load(sys.stdin).get("deploy", {}).get("id", "?"))' <<<"$render")"
else
  echo "No RENDER_DEPLOY_HOOK: deploy $sha from the aqualens-api page on Render (Manual Deploy > Deploy latest commit); waiting for it."
fi

# The web app: built here against the hosted API URL, uploaded prebuilt. `vercel link --yes
# --project` creates the project the first time; vercel.json carries the install and build.
export NEXT_PUBLIC_API_URL=$PRODUCTION_API_URL NEXT_PUBLIC_SITE_URL=$PRODUCTION_WEB_URL NEXT_PUBLIC_REVISION=$sha
export VERCEL_TELEMETRY_DISABLED=1
npm install --global --no-fund --no-audit "$VERCEL_CLI" >/dev/null
cd frontend
vercel link --yes --project "$VERCEL_PROJECT" --scope "$VERCEL_TEAM" --token "$VERCEL_TOKEN" >/dev/null
vercel pull --yes --environment=production --scope "$VERCEL_TEAM" --token "$VERCEL_TOKEN" >/dev/null
vercel build --prod --token "$VERCEL_TOKEN" 2>&1 | tail -5
web_url=$(vercel deploy --prebuilt --prod --yes --scope "$VERCEL_TEAM" --token "$VERCEL_TOKEN" \
  -m gitlabDeployment=1 -m gitlabCommitSha="$sha" | tail -1)
echo "Vercel deployment: $web_url"
cd ..

# The API: a Render build takes a few minutes, and a free instance adds a cold start.
for attempt in $(seq 1 60); do
  live=$(curl -sS --max-time 30 "$PRODUCTION_API_URL/api/v1/verified" 2>/dev/null \
    | python3 -c 'import json,sys; print(json.load(sys.stdin)["build"].get("revision") or "")' 2>/dev/null || true)
  if [ "$live" = "$sha" ]; then echo "API serves $sha"; break; fi
  if [ "$attempt" = 60 ]; then echo "the API did not come up with $sha within 20 minutes (serving ${live:-nothing})" >&2; exit 1; fi
  sleep 20
done
# The web app: the production alias moves to the new deployment once it is ready; /healthz names
# the commit it was built from.
for attempt in $(seq 1 30); do
  web=$(curl -sS --max-time 30 "$PRODUCTION_WEB_URL/healthz" 2>/dev/null \
    | python3 -c 'import json,sys; print(json.load(sys.stdin).get("revision") or "")' 2>/dev/null || true)
  if [ "$web" = "$sha" ]; then echo "web app serves $sha"; break; fi
  if [ "$attempt" = 30 ]; then echo "the web app did not come up with $sha within 10 minutes (serving ${web:-nothing})" >&2; exit 1; fi
  sleep 20
done
printf 'DEPLOY_URL=%s\nAPI_URL=%s\n' "$PRODUCTION_WEB_URL" "$PRODUCTION_API_URL" | tee deploy.env
API_URL=$PRODUCTION_API_URL DEPLOY_URL=$PRODUCTION_WEB_URL deploy/gcp/verify.sh
