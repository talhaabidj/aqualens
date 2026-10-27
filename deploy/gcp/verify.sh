#!/usr/bin/env bash
# Production monitor: the live service answers, and production runs the science it was released
# with. Fails the pipeline when the API or the web app does not answer, when Earth Truth on the
# deployed build reports a new failure, when insufficient looks jump (/api/v1/health/science), or
# when a configured Gemini model is no longer served (/api/v1/health/models). Runs after a deploy (monitor-production, URLs from the
# deploy job) and every day on the schedule (production-health, URLs from the GCP variables, the
# same way deploy.sh names the Cloud Run services). Each run leaves a record in
# reports/production-health/ (health.json, metrics.txt), so the job history is the uptime record.
set -euo pipefail
if [ -z "${API_URL:-}" ] && [ -n "${GCP_WIF_PROVIDER:-}" ]; then
  PROJECT_NUMBER="$(cut -d/ -f2 <<<"$GCP_WIF_PROVIDER")"
  API_URL="https://aqualens-api-$PROJECT_NUMBER.$GCP_REGION.run.app"
  DEPLOY_URL="https://aqualens-web-$PROJECT_NUMBER.$GCP_REGION.run.app"
fi
: "${API_URL:?}" "${DEPLOY_URL:?}"
OUT=reports/production-health
mkdir -p "$OUT"
# An outage stops the script at its first failed request; still leave a record of the failed run
# (production_up 0), so the uptime series shows the outage instead of a gap.
on_exit() {
  local code=$?
  if [ "$code" != 0 ] && [ ! -f "$OUT/metrics.txt" ]; then
    printf 'production_up 0\n' >"$OUT/metrics.txt"
    printf '{"checked_at": "%s", "up": false, "exit_code": %s}\n' "$(date -u +%FT%TZ)" "$code" >"$OUT/health.json"
  fi
}
trap on_exit EXIT

for attempt in 1 2 3 4 5 6; do
  curl -sSf --max-time 30 "$API_URL/api/v1/health" >/dev/null && break
  echo "API not ready (attempt $attempt); cold start can take a while" && sleep 10
done
api_s=$(curl -sSf --max-time 30 -o /dev/null -w "%{time_total}" "$API_URL/api/v1/health")
# The first /verified after a cold start builds its caches and can pass 60 s (Render free tier,
# 27 Oct): curl retries a timeout or a transient answer (408, 429, 500, 502-504) three times.
curl -sSf --max-time 60 --retry 3 --retry-delay 10 "$API_URL/api/v1/verified" -o "$OUT/verified.json"
# Newer checks. A deployed build from before them answers 404: "not checked", not an outage. Any
# other failure of these endpoints (5xx, a timeout) fails the run like the checks above.
optional_check() {
  local url=$1 out=$2 fallback=$3 code
  code=$(curl -sS --max-time 60 -o "$out" -w '%{http_code}' "$url") || code=000
  if [ "$code" = 404 ]; then
    echo "$fallback" >"$out"
  elif [ "$code" != 200 ]; then
    echo "$url answered $code" >&2
    return 1
  fi
}
optional_check "$API_URL/api/v1/health/science" "$OUT/science.json" \
  '{"status": "not_checked", "window_days": null, "recent": {"n": null, "insufficient_share": null}}'
optional_check "$API_URL/api/v1/health/models" "$OUT/models.json" '{"status": "not_checked", "models": []}'
web=$(curl -sSL --max-time 30 -o /dev/null -w "%{http_code} %{time_total}" "$DEPLOY_URL/")
API_S=$api_s WEB="$web" OUT="$OUT" python3 - <<'PY'
import json, os
from datetime import UTC, datetime

out = os.environ["OUT"]
d = json.load(open(f"{out}/verified.json"))
et, build = d["earth_truth"], d["build"]
web_code, web_s = os.environ["WEB"].split()
record = {
    "checked_at": datetime.now(UTC).isoformat(timespec="seconds"),
    "api_health_s": float(os.environ["API_S"]),
    "web_status": int(web_code),
    "web_s": float(web_s),
    "build": build["version"],
    "revision": build.get("revision"),
    "science_version": build["science_version"],
    "earth_truth": et["status"],
    "new_violations": len(et["summary"]["new_violations"]),
    # Confidence of the last week's assessments against the week before (app.services.science_health).
    "science_health": json.load(open(f"{out}/science.json")),
    # Gemini models still served? (app.services.model_health)
    "models": json.load(open(f"{out}/models.json")),
}
science = record["science_health"]
models = record["models"]
up = int(
    200 <= record["web_status"] < 300
    and et["status"] != "fail"
    and science["status"] != "degraded"
    and models["status"] != "retired"
)
# Stated in the record, so its readers need not repeat the rule (the early-exit trap writes false).
record["up"] = bool(up)
json.dump(record, open(f"{out}/health.json", "w"), indent=2)
open(f"{out}/metrics.txt", "w").write(
    f"production_up {up}\nproduction_api_health_s {record['api_health_s']:.3f}\n"
    f"production_web_s {record['web_s']:.3f}\n"
)
print(f"production build {record['build']} ({record['revision'] or '?'}), science v{record['science_version']}")
print(f"API health {record['api_health_s']:.2f} s; web {record['web_status']} in {record['web_s']:.2f} s")
print(f"Earth Truth on the deployed build: {et['status']}, {et['summary']['sites']} scenes, "
      f"{record['new_violations']} new violations")
recent = science["recent"]
gone = [m["name"] for m in models["models"] if m.get("available") is False]
print(f"Gemini models: {models['status']}" + (f" (gone: {', '.join(gone)})" if gone else ""))
print(f"science health: {science['status']} ({recent['n']} assessments in {science['window_days']} days, "
      f"insufficient share {recent['insufficient_share']})")
raise SystemExit(0 if up else 1)
PY
