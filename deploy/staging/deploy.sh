#!/usr/bin/env bash
# Staging: the candidate images this pipeline built, deployed and checked inside the pipeline before
# anyone gives the release or production go-ahead. Like production (deploy/gcp/deploy.sh), migrations
# run first as a one-off container, then the API and the web app start from the exact images by SHA.
# Then the production checks run against it (deploy/gcp/verify.sh: health, the web app, Earth Truth on
# the deployed build, science health, Gemini models) and one real assessment on live Sentinel-2
# imagery (smoke.py). Everything runs on the job's Docker-in-Docker host and stops with the job.
#
# Needs: API_IMAGE, WEB_IMAGE (registry refs), a Docker daemon (DOCKER_HOST), bash, curl, python3.
# Containers share the Docker host's network, so the job reaches them at $STAGING_HOST.
set -euo pipefail
: "${API_IMAGE:?}" "${WEB_IMAGE:?}"
HOST=${STAGING_HOST:-docker}
DB_URL=postgresql+psycopg://aqualens:aqualens@localhost:5432/aqualens
API_ENV=(-e "DATABASE_URL=$DB_URL" -e GOOGLE_API_KEY=staging-no-key -e AQUALENS_FAKE_GEMINI=1
  -e AQUALENS_ENVIRONMENT=staging -e "AQUALENS_REVISION=${CI_COMMIT_SHA:-unknown}"
  -e "AQUALENS_VERSION=${RELEASE_VERSION:-staging}" -e CORS_ALLOW_ORIGINS=http://localhost:3000)

wait_for() {  # url, seconds
  for _ in $(seq 1 "$2"); do curl -sf -o /dev/null "$1" && return 0; sleep 1; done
  echo "$1 did not answer within $2 s" >&2
  return 1
}

for image in "$API_IMAGE" "$WEB_IMAGE"; do
  docker image inspect "$image" >/dev/null 2>&1 || docker pull -q "$image"
done
docker run -d --name staging-db --network host -e POSTGRES_USER=aqualens -e POSTGRES_PASSWORD=aqualens \
  -e POSTGRES_DB=aqualens postgis/postgis:16-3.4 >/dev/null
# The PostGIS image restarts its server once after its init scripts, so wait on TCP and retry.
for _ in $(seq 1 60); do docker exec staging-db pg_isready -h localhost -U aqualens -q && break; sleep 1; done
# The migration job, as in production: the API image runs alembic once, then exits.
for attempt in 1 2 3 4 5; do
  docker run --rm --network host "${API_ENV[@]}" "$API_IMAGE" alembic upgrade head && break
  [ "$attempt" = 5 ] && exit 1
  echo "database not ready (attempt $attempt)"; sleep 5
done
docker run -d --name staging-api --network host "${API_ENV[@]}" "$API_IMAGE" >/dev/null
docker run -d --name staging-web --network host -e PORT=3000 -e HOSTNAME=0.0.0.0 "$WEB_IMAGE" >/dev/null
wait_for "http://$HOST:8000/api/v1/health" 90 || { docker logs staging-api | tail -40; exit 1; }
wait_for "http://$HOST:3000/" 90 || { docker logs staging-web | tail -40; exit 1; }
echo "staging up: API $API_IMAGE, web $WEB_IMAGE"

API_URL="http://$HOST:8000" DEPLOY_URL="http://$HOST:3000" deploy/gcp/verify.sh
python3 deploy/staging/smoke.py "http://$HOST:8000" reports/production-health/smoke.json
