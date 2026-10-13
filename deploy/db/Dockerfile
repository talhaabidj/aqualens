# syntax=docker/dockerfile:1.19
#
# Local/CI database matching production (Cloud SQL for PostgreSQL 16 with PostGIS + pgvector).
# Built from the official multi-arch postgres image, so it runs natively on amd64 and arm64
# (the postgis/postgis images are amd64-only). Packages come from the PGDG apt repository
# that the official image already trusts.

ARG POSTGRES_IMAGE=postgres:16-trixie@sha256:ca0bd484cb98bf4b24eb1010e73fb3fcbd6714d240fbc1a10eea5b7dbecb641d
FROM ${POSTGRES_IMAGE}

ARG POSTGIS_MAJOR=3
RUN --mount=type=cache,target=/var/cache/apt,sharing=locked \
    --mount=type=cache,target=/var/lib/apt,sharing=locked \
    rm -f /etc/apt/apt.conf.d/docker-clean \
    && apt-get update \
    && apt-get install -y --no-install-recommends \
        "postgresql-${PG_MAJOR}-postgis-${POSTGIS_MAJOR}" \
        "postgresql-${PG_MAJOR}-pgvector"

LABEL org.opencontainers.image.title="aqualens-db" \
      org.opencontainers.image.description="PostgreSQL 16 + PostGIS 3 + pgvector for AquaLens"
