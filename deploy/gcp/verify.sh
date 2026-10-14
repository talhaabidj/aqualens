#!/usr/bin/env bash
# Post-deploy monitor: the live service answers, and production runs the science it was released
# with. Fails the pipeline when Earth Truth on the deployed build reports a new failure.
set -euo pipefail
: "${API_URL:?}" "${DEPLOY_URL:?}"

for attempt in 1 2 3 4 5 6; do
  curl -sSf --max-time 30 "$API_URL/api/v1/health" >/dev/null && break
  echo "API not ready (attempt $attempt); cold start can take a while" && sleep 10
done
curl -sSf --max-time 30 "$API_URL/api/v1/health"
echo
curl -sSf --max-time 60 "$API_URL/api/v1/verified" -o verified.json
python3 - <<'PY'
import json
d = json.load(open("verified.json"))
et, build = d["earth_truth"], d["build"]
print(f"production build {build['version']} ({build.get('revision') or '?'}), science v{build['science_version']}")
print(f"Earth Truth on the deployed build: {et['status']}, {et['summary']['sites']} scenes, "
      f"{len(et['summary']['new_violations'])} new violations")
raise SystemExit(1 if et["status"] == "fail" else 0)
PY
curl -sSf --max-time 30 -o /dev/null -w "web %{http_code} in %{time_total}s\n" "$DEPLOY_URL/"
