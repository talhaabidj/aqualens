#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

if ! command -v docker >/dev/null 2>&1; then
  echo "Docker CLI not found. Install Docker Desktop and retry."
  exit 1
fi

if [[ ! -f ".env" ]]; then
  cp .env.example .env
fi

# Stamp the build with the commit so /verified shows which code is running.
GIT_REVISION="$(git rev-parse --short HEAD 2>/dev/null || echo unknown)"
export GIT_REVISION
exec docker compose up --build
