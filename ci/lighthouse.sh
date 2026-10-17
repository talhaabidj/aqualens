#!/usr/bin/env bash
# Lighthouse on the running e2e stack (desktop preset, Playwright's Chromium): the landing page, the
# dashboard, /verified and a finished assessment. ci/lighthouse_check.py then fails the job when a
# page breaks a budget (largest contentful paint 2.5 s, cumulative layout shift 0.1) and reports the
# rest. Lighthouse that cannot be installed or started is skipped with a message: an npm or browser
# outage says nothing about the pages. Usage, from the repository root: ci/lighthouse.sh [out-dir]
set -u
OUT=${1:-reports/lighthouse}
BASE=${PLAYWRIGHT_BASE_URL:-http://localhost:3000}
API=${NEXT_PUBLIC_API_URL:-http://localhost:8000}
LIGHTHOUSE=13.5.0
mkdir -p "$OUT"
if ! npm install --no-save --no-fund --no-audit --loglevel=error --prefix /tmp/lighthouse "lighthouse@$LIGHTHOUSE" >/dev/null; then
  echo "could not install Lighthouse $LIGHTHOUSE; skipped"
  exit 0
fi
CHROME_PATH=$(cd frontend && node -e 'console.log(require("@playwright/test").chromium.executablePath())')
export CHROME_PATH
session=$(curl -sf "$API/api/v1/sessions?limit=20" | python3 -c 'import json, sys
done = [s for s in json.load(sys.stdin) if s["status"] == "complete"]
print(done[0]["id"] if done else "")')
pages="landing:/ dashboard:/dashboard verified:/verified"
[ -n "$session" ] && pages="$pages assessment:/sessions/$session"
for page in $pages; do
  name=${page%%:*}
  path=${page#*:}
  if ! /tmp/lighthouse/node_modules/.bin/lighthouse "$BASE$path" --preset=desktop --quiet \
      --only-categories=performance,accessibility,best-practices \
      --chrome-flags="--headless=new --no-sandbox --disable-gpu" \
      --output=json --output-path="$OUT/$name.json"; then
    echo "Lighthouse could not run on $path; skipped"
    exit 0
  fi
done
python3 ci/lighthouse_check.py "$OUT"
