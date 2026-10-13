#!/bin/sh
# Container entrypoint for the AquaLens API.
# - Binds uvicorn to $PORT (Cloud Run / Render set it; 8000 otherwise) via uvicorn's UVICORN_* env.
# - AQUALENS_MIGRATE_ON_START=1 applies migrations first, for hosts without a separate job.
# - exec hands PID 1 to the server so SIGTERM reaches it directly.
set -eu

export UVICORN_PORT="${UVICORN_PORT:-${PORT:-8000}}"

if [ "${AQUALENS_MIGRATE_ON_START:-0}" = "1" ]; then
    alembic upgrade head
fi

exec "$@"
