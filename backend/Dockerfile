# syntax=docker/dockerfile:1.19
#
# AquaLens API image.
#
#   builder  resolves the pinned dependencies into /opt/venv with uv (wheels only, no compiler),
#            drops bundled test suites and strips debug symbols from native libraries (-95 MB)
#   runtime  python slim + WeasyPrint's shared libraries + the venv + app code, run as non-root
#   test     runtime + dev tools + tests; `docker build --target test .` runs the suite against
#            the exact bytes that ship
#
# Every dependency ships manylinux wheels for amd64 and arm64 (rasterio bundles its own GDAL,
# pyproj its own PROJ, Shapely its own GEOS), so the runtime needs no GDAL, compiler or headers.
# Migrations are not run on start; run `alembic upgrade head` as a separate job (compose
# `migrate` service, Cloud Run Job) or set AQUALENS_MIGRATE_ON_START=1 for single-container hosts.

ARG PYTHON_IMAGE=python:3.13-slim-trixie@sha256:70729b46c69b4f1e97c4822c1af3df53a1476cf5ddc6c087c0c10bc3a5678c2f
ARG UV_IMAGE=ghcr.io/astral-sh/uv:0.13.1@sha256:4a1f3666816dafadd20ceb71eac9a7d56d7ef30279f7d64048519ab901ada336

FROM ${UV_IMAGE} AS uv

# ---------------------------------------------------------------------------------------------
FROM ${PYTHON_IMAGE} AS builder

COPY --from=uv /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    UV_NO_BUILD=1

RUN --mount=type=cache,target=/var/cache/apt,sharing=locked \
    --mount=type=cache,target=/var/lib/apt,sharing=locked \
    rm -f /etc/apt/apt.conf.d/docker-clean \
    && apt-get update \
    && apt-get install -y --no-install-recommends binutils

RUN --mount=type=cache,target=/root/.cache/uv \
    --mount=type=bind,source=requirements.txt,target=/tmp/requirements.txt \
    uv venv /opt/venv \
    && uv pip install --python /opt/venv/bin/python -r /tmp/requirements.txt \
    && site=$(/opt/venv/bin/python -c 'import sysconfig; print(sysconfig.get_paths()["purelib"])') \
    && find "$site" -mindepth 2 -type d \( -name tests -o -name test \) -prune -exec rm -rf {} + \
    && find "$site" -type f -name '*.so*' -exec strip --strip-unneeded {} +

# ---------------------------------------------------------------------------------------------
FROM ${PYTHON_IMAGE} AS runtime

ARG VERSION=dev
ARG REVISION=unknown
LABEL org.opencontainers.image.title="aqualens-api" \
      org.opencontainers.image.description="AquaLens freshwater monitoring API (FastAPI)" \
      org.opencontainers.image.source="https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens" \
      org.opencontainers.image.licenses="MIT" \
      org.opencontainers.image.version="${VERSION}" \
      org.opencontainers.image.revision="${REVISION}"

# WeasyPrint renders through Pango/HarfBuzz (Pillow handles images, so no cairo/gdk-pixbuf).
# python:slim ships almost no fonts; DejaVu + Liberation give Pango real fallbacks for the PDF.
RUN --mount=type=cache,target=/var/cache/apt,sharing=locked \
    --mount=type=cache,target=/var/lib/apt,sharing=locked \
    rm -f /etc/apt/apt.conf.d/docker-clean \
    && apt-get update \
    && apt-get install -y --no-install-recommends \
        libpango-1.0-0 \
        libpangoft2-1.0-0 \
        libharfbuzz-subset0 \
        shared-mime-info \
        fontconfig \
        fonts-dejavu-core \
        fonts-liberation \
    && fc-cache -f

# MALLOC_ARENA_MAX: imagery reads run in thread pools, and glibc gives each thread its own arena,
# which fragments freed band stacks (a 12-month trend peaked 50 MiB higher with the default).
ENV PATH=/opt/venv/bin:$PATH \
    MALLOC_ARENA_MAX=2 \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONFAULTHANDLER=1 \
    MPLCONFIGDIR=/opt/mplconfig \
    XDG_CACHE_HOME=/tmp/.cache \
    UPLOAD_DIR=/app/data/uploads \
    REPORT_DIR=/app/data/reports \
    PORT=8000 \
    AQUALENS_VERSION=${VERSION} \
    AQUALENS_REVISION=${REVISION}

RUN groupadd --system --gid 10001 aqualens \
    && useradd --system --uid 10001 --gid aqualens --no-create-home --shell /usr/sbin/nologin aqualens

COPY --from=builder /opt/venv /opt/venv

WORKDIR /app
# Code stays root-owned and read-only to the service user; only data/ is writable.
COPY --chmod=0755 docker-entrypoint.sh /usr/local/bin/docker-entrypoint
COPY alembic.ini ./
COPY alembic ./alembic
COPY app ./app
# Reference scenes (1.2 MB): the API re-runs Earth Truth on them for the public /verified page.
COPY truth ./truth
# Approval ledgers (ci/approval_ledger.py): every go-ahead behind each release, on /verified.
COPY ledgers ./ledgers
RUN python -m compileall -q -j 0 app alembic \
    && python -c "import matplotlib.font_manager" \
    && chmod -R a+rX "$MPLCONFIGDIR" \
    && install -d -o aqualens -g aqualens /app/data/uploads /app/data/reports

USER 10001:10001
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --retries=3 \
    CMD ["python", "-c", "import os,urllib.request as r; r.urlopen('http://127.0.0.1:%s/api/v1/health' % os.environ.get('PORT', '8000'), timeout=4)"]

ENTRYPOINT ["docker-entrypoint"]
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--proxy-headers", "--forwarded-allow-ips", "*", "--no-server-header", "--timeout-graceful-shutdown", "20"]

# ---------------------------------------------------------------------------------------------
FROM runtime AS test

USER root
COPY --from=uv /uv /usr/local/bin/uv
RUN --mount=type=cache,target=/root/.cache/uv \
    --mount=type=bind,source=pyproject.toml,target=/tmp/pyproject.toml \
    UV_PYTHON_DOWNLOADS=never uv pip install --python /opt/venv/bin/python \
        -r /tmp/pyproject.toml --extra dev
COPY pyproject.toml ./
COPY tests ./tests
RUN DATABASE_URL=sqlite:////tmp/aqualens-test.db GOOGLE_API_KEY=test-key \
    python -m pytest -q -p no:cacheprovider tests

# ---------------------------------------------------------------------------------------------
# Default target: a plain `docker build` ships the runtime (BuildKit skips the test stage).
FROM runtime AS release
