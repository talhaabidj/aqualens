#!/usr/bin/env bash
# Lighthouse on the running e2e stack (desktop preset, Playwright's Chromium): the landing page, the
# dashboard, /verified and a finished assessment. ci/lighthouse_check.py then fails the job when a
# page breaks a budget (largest contentful paint 2.5 s, cumulative layout shift 0.1) and reports the
# rest. Only a Lighthouse that cannot be installed or a browser that cannot start is skipped (an npm
# or browser outage says nothing about the pages); a page that does not answer or that Lighthouse
# cannot measure (no paint, an error status) fails the job, after the other pages are measured and
# checked. Usage, from the repository root: ci/lighthouse.sh [out-dir]
set -u
OUT=${1:-reports/lighthouse}
BASE=${PLAYWRIGHT_BASE_URL:-http://localhost:3000}
API=${NEXT_PUBLIC_API_URL:-http://localhost:8000}
LIGHTHOUSE=13.5.0
FLAGS="--headless=new --no-sandbox --disable-gpu"
mkdir -p "$OUT"
if ! npm install --no-save --no-fund --no-audit --loglevel=error --prefix /tmp/lighthouse "lighthouse@$LIGHTHOUSE" >/dev/null; then
  echo "could not install Lighthouse $LIGHTHOUSE; skipped"
  exit 0
fi
CHROME_PATH=$(cd frontend && node -e 'console.log(require("@playwright/test").chromium.executablePath())')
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
for page in $pages; do
  name=${page%%:*}
  path=${page#*:}
  if ! curl -sf -o /dev/null --max-time 30 "$BASE$path"; then
    failed="$failed $path (does not answer)"
    continue
  fi
  if ! /tmp/lighthouse/node_modules/.bin/lighthouse "$BASE$path" --preset=desktop --quiet \
      --only-categories=performance,accessibility,best-practices \
      --chrome-flags="$FLAGS" --output=json --output-path="$OUT/$name.json"; then
    rm -f "$OUT/$name.json"
    failed="$failed $path (Lighthouse could not measure it)"
  fi
done
python3 ci/lighthouse_check.py "$OUT"
checked=$?
if [ -n "$failed" ]; then
  echo "Pages that failed:$failed"
  exit 1
fi
exit "$checked"
