# syntax=docker/dockerfile:1.19
#
# CI image for the Python jobs (backend, earth-truth, upstream-watch): everything those jobs used to
# apt-get and pip-install on every run, installed once.
#
#   - WeasyPrint's shared libraries and fonts, exactly as in backend/Dockerfile (no GDAL: rasterio,
#     pyproj and Shapely ship manylinux wheels with GDAL, PROJ and GEOS bundled)
#   - the tools Eco CI needs to measure a job (git curl jq gawk bc)
#   - the pinned runtime and dev dependencies in /opt/venv, on PATH
#
# Built by the `ci-image` job only when this file, backend/requirements.txt or backend/pyproject.toml
# changes, and pushed to the project's container registry. Jobs run the code from the checkout
# (`python -m pytest`, `python -m app...`); the app itself is not installed into the image.
#
# Build context: backend/ (its .dockerignore allow-lists requirements.txt and pyproject.toml).

ARG PYTHON_IMAGE=python:3.13-slim-trixie@sha256:70729b46c69b4f1e97c4822c1af3df53a1476cf5ddc6c087c0c10bc3a5678c2f
ARG UV_IMAGE=ghcr.io/astral-sh/uv:0.13.1@sha256:4a1f3666816dafadd20ceb71eac9a7d56d7ef30279f7d64048519ab901ada336

FROM ${UV_IMAGE} AS uv

# ---------------------------------------------------------------------------------------------
# Resolve the pinned dependencies into /opt/venv (wheels only), then drop bundled test suites and
# strip debug symbols from native libraries, as backend/Dockerfile does.
FROM ${PYTHON_IMAGE} AS builder

COPY --from=uv /uv /usr/local/bin/uv
ENV UV_PYTHON_DOWNLOADS=never \
    UV_NO_BUILD=1 \
    UV_LINK_MODE=copy

RUN apt-get update \
    && apt-get install -y --no-install-recommends binutils \
    && rm -rf /var/lib/apt/lists/*

RUN --mount=type=bind,source=requirements.txt,target=/tmp/requirements.txt \
    --mount=type=bind,source=pyproject.toml,target=/tmp/pyproject.toml \
    uv venv /opt/venv \
    && uv pip install --no-cache --python /opt/venv/bin/python -r /tmp/requirements.txt \
    && uv pip install --no-cache --python /opt/venv/bin/python -r /tmp/pyproject.toml --extra dev \
    && site=$(/opt/venv/bin/python -c 'import sysconfig; print(sysconfig.get_paths()["purelib"])') \
    && find "$site" -mindepth 2 -type d \( -name tests -o -name test \) -prune -exec rm -rf {} + \
    && find "$site" -type f -name '*.so*' -exec strip --strip-unneeded {} +

# ---------------------------------------------------------------------------------------------
FROM ${PYTHON_IMAGE}

LABEL org.opencontainers.image.title="aqualens-ci-python" \
      org.opencontainers.image.description="AquaLens CI image for the Python jobs" \
      org.opencontainers.image.source="https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens" \
      org.opencontainers.image.licenses="MIT"

RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        libpango-1.0-0 \
        libpangoft2-1.0-0 \
        libharfbuzz-subset0 \
        shared-mime-info \
        fontconfig \
        fonts-dejavu-core \
        fonts-liberation \
        git curl jq gawk bc ca-certificates \
    && fc-cache -f \
    && rm -rf /var/lib/apt/lists/*

COPY --from=uv /uv /usr/local/bin/uv
COPY --from=builder /opt/venv /opt/venv
ENV UV_PYTHON_DOWNLOADS=never \
    VIRTUAL_ENV=/opt/venv \
    PATH=/opt/venv/bin:$PATH \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    MPLCONFIGDIR=/opt/mplconfig

RUN python -c "import matplotlib.font_manager, rasterio, weasyprint" \
    && chmod -R a+rX "$MPLCONFIGDIR"
