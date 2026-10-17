#!/usr/bin/env bash
# Lighthouse on the running e2e stack (desktop preset, Playwright's Chromium): the landing page, the
# dashboard, /verified and a finished assessment. ci/lighthouse_check.py then fails the job when a
# page breaks a budget (largest contentful paint 2.5 s, cumulative layout shift 0.1) and reports the
# rest. A Lighthouse that cannot be installed or a browser that cannot start is skipped (an npm or
# browser outage says nothing about the pages). A page that does not answer, or that Lighthouse
# reports as broken (no paint, a failed document request), fails the job after the other pages are
# measured and checked; Lighthouse's own errors are retried and then reported as unmeasured.
# Usage, from the repository root: ci/lighthouse.sh [out-dir]
set -u
OUT=${1:-reports/lighthouse}
BASE=${PLAYWRIGHT_BASE_URL:-http://localhost:3000}
API=${NEXT_PUBLIC_API_URL:-http://localhost:8000}
LIGHTHOUSE=13.5.0
FLAGS="--headless=new --no-sandbox --disable-gpu"
mkdir -p "$OUT"
# LIGHTHOUSE_BIN and CHROME_PATH may be given (tests of this script); CI installs and finds them.
LH=${LIGHTHOUSE_BIN:-/tmp/lighthouse/node_modules/.bin/lighthouse}
if [ -z "${LIGHTHOUSE_BIN:-}" ] && ! npm install --no-save --no-fund --no-audit --loglevel=error --prefix /tmp/lighthouse "lighthouse@$LIGHTHOUSE" >/dev/null; then
  echo "could not install Lighthouse $LIGHTHOUSE; skipped"
  exit 0
fi
CHROME_PATH=${CHROME_PATH:-$(cd frontend && node -e 'console.log(require("@playwright/test").chromium.executablePath())')}
export CHROME_PATH
# shellcheck disable=SC2086
if ! "$CHROME_PATH" $FLAGS --dump-dom about:blank >/dev/null 2>&1; then
  echo "the browser at $CHROME_PATH does not start; Lighthouse skipped"
  exit 0
fi
session=$(curl -sf "$API/api/v1/sessions?limit=20" | python3 -c 'import json, sys
done = [s for s in json.load(sys.stdin) if s["status"] == "complete"]
print(done[0]["id"] if done else "")')
pages="landing:/ dashboard:/dashboard verified:/verified"
[ -n "$session" ] && pages="$pages assessment:/sessions/$session"
failed=""
unmeasured=""
for page in $pages; do
  name=${page%%:*}
  path=${page#*:}
  if ! curl -sf -o /dev/null --max-time 30 "$BASE$path"; then
    failed="$failed $path (does not answer)"
    continue
  fi
  # Lighthouse names its errors: page errors (the page never painted, its document request failed,
  # it is not HTML) fail the job at once; anything else is Lighthouse itself (NO_NAVSTART: its
  # trace recording failed under load), retried twice, then reported as unmeasured.
  for attempt in 1 2 3; do
    if "$LH" "$BASE$path" --preset=desktop --quiet \
        --only-categories=performance,accessibility,best-practices \
        --chrome-flags="$FLAGS" --output=json --output-path="$OUT/$name.json" 2>"$OUT/$name.err"; then
      code=""
      break
    fi
    rm -f "$OUT/$name.json"
    code=$(grep -oE '\(([A-Z_]+)\)' "$OUT/$name.err" | tail -1 | tr -d '()')
    code=${code:-UNKNOWN}  # a failure without a code is still a failure
    case "$code" in
      NO_FCP|NO_LCP|ERRORED_DOCUMENT_REQUEST|FAILED_DOCUMENT_REQUEST|NOT_HTML|PAGE_HUNG|CHROME_INTERSTITIAL_ERROR|INVALID_URL|DNS_FAILURE)
        break ;;
    esac
    echo "Lighthouse error on $path ($code), attempt $attempt"
  done
  rm -f "$OUT/$name.err"
  case "$code" in
    "") ;;
    NO_FCP|NO_LCP|ERRORED_DOCUMENT_REQUEST|FAILED_DOCUMENT_REQUEST|NOT_HTML|PAGE_HUNG|CHROME_INTERSTITIAL_ERROR|INVALID_URL|DNS_FAILURE)
      failed="$failed $path ($code)" ;;
    *) unmeasured="$unmeasured $path ($code)" ;;
  esac
done
python3 ci/lighthouse_check.py "$OUT"
checked=$?
[ -n "$unmeasured" ] && echo "Not measured (Lighthouse errors after 3 tries):$unmeasured"
if [ -n "$failed" ]; then
  echo "Pages that failed:$failed"
  exit 1
fi
exit "$checked"
