# syntax=docker/dockerfile:1.19
#
# AquaLens web image (Next.js standalone output).
#
#   deps     installs the locked dependency graph once per lockfile change (pnpm store cache mount)
#   builder  `next build` with output=standalone; NEXT_PUBLIC_* values are inlined at build time
#   runtime  node alpine + traced server files + static assets only, run as the non-root node user
#
# NEXT_PUBLIC_API_URL / NEXT_PUBLIC_SITE_URL are compiled into the client bundle, so build one
# image per environment:  docker build --build-arg NEXT_PUBLIC_API_URL=https://api.example .

ARG NODE_IMAGE=node:24-alpine@sha256:44fce696f38ba8c987c4db89954051000bbd05ffd8d8659ba15ed4a8602e937f
ARG PNPM_VERSION=12.11.2

FROM ${NODE_IMAGE} AS base
ARG PNPM_VERSION
ENV PNPM_HOME=/pnpm \
    PATH=/pnpm:$PATH \
    NEXT_TELEMETRY_DISABLED=1
# Install pnpm through npm rather than corepack: corepack's bundled signing keys go stale.
RUN npm install --global --no-fund --no-audit "pnpm@${PNPM_VERSION}" \
    && pnpm config set store-dir /pnpm/store
WORKDIR /app

# ---------------------------------------------------------------------------------------------
FROM base AS deps
# pnpm-workspace.yaml carries the supply-chain policy (release age, trust) for this install.
COPY package.json pnpm-lock.yaml pnpm-workspace.yaml ./
RUN --mount=type=cache,id=pnpm-store,target=/pnpm/store \
    pnpm install --frozen-lockfile --prefer-offline --config.trust-lockfile=true
# ^ trusts the lockfile the CI job lockfile-policy verified (release age and publishing trust).

# ---------------------------------------------------------------------------------------------
FROM base AS builder
ARG NEXT_PUBLIC_API_URL=http://localhost:8000
ARG NEXT_PUBLIC_SITE_URL=http://localhost:3000
ENV NEXT_PUBLIC_API_URL=${NEXT_PUBLIC_API_URL} \
    NEXT_PUBLIC_SITE_URL=${NEXT_PUBLIC_SITE_URL} \
    NEXT_OUTPUT=standalone \
    NODE_ENV=production
COPY --from=deps /app/node_modules ./node_modules
COPY . .
RUN --mount=type=cache,id=next-cache,target=/app/.next/cache \
    pnpm build \
    && cd .next/standalone/node_modules/.pnpm \
    && rm -rf typescript@* @img+sharp-libvips-linux-* @img+sharp-linux-*
# ^ the tracer also copies TypeScript (only needed to read next.config.ts at build time) and the
#   glibc libvips build; the runtime is musl and uses @img/sharp-*-linuxmusl-*.

# ---------------------------------------------------------------------------------------------
FROM ${NODE_IMAGE} AS runtime

ARG VERSION=dev
ARG REVISION=unknown
LABEL org.opencontainers.image.title="aqualens-web" \
      org.opencontainers.image.description="AquaLens web app (Next.js)" \
      org.opencontainers.image.source="https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens" \
      org.opencontainers.image.licenses="MIT" \
      org.opencontainers.image.version="${VERSION}" \
      org.opencontainers.image.revision="${REVISION}"

# tini forwards SIGTERM and reaps zombies, so the server shuts down cleanly as PID 1's child.
# The server never uses npm, npx, corepack or yarn; removing them drops their CVE surface.
RUN apk add --no-cache tini \
    && rm -rf /usr/local/lib/node_modules /usr/local/bin/npm /usr/local/bin/npx \
              /usr/local/bin/corepack /opt/yarn-* /usr/local/bin/yarn /usr/local/bin/yarnpkg

ENV NODE_ENV=production \
    NEXT_TELEMETRY_DISABLED=1 \
    HOSTNAME=0.0.0.0 \
    PORT=3000

WORKDIR /app
# Server code stays root-owned; only the image-optimisation cache is writable by `node`.
COPY --from=builder /app/public ./public
COPY --from=builder /app/.next/standalone ./
COPY --from=builder /app/.next/static ./.next/static
RUN install -d -o node -g node /app/.next/cache

USER node
EXPOSE 3000

HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
    CMD ["node", "-e", "fetch(`http://127.0.0.1:${process.env.PORT}/healthz`).then(r=>process.exit(r.ok?0:1),()=>process.exit(1))"]

ENTRYPOINT ["/sbin/tini", "--"]
CMD ["node", "server.js"]
