import { loadEnvConfig } from "@next/env";
import type { NextConfig } from "next";
import path from "node:path";

const cwd = process.cwd();
const envDirectory = path.basename(cwd) === "frontend" ? path.resolve(cwd, "..") : cwd;
loadEnvConfig(envDirectory);

// Content-Security-Policy: everything the browser may load or call, by purpose. The map tiles,
// glyphs and imagery hosts come from public/map-styles and the scene thumbnails; the API origin is
// the build's NEXT_PUBLIC_API_URL. Next.js needs inline scripts for hydration, so script-src allows
// 'unsafe-inline' (no remote script host is allowed); development also needs 'unsafe-eval'.
const API_ORIGIN = new URL(process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000").origin;
const SITE_URL = process.env.NEXT_PUBLIC_SITE_URL ?? "http://localhost:3000";
const HTTPS = SITE_URL.startsWith("https://");
const TILE_HOSTS = [
  "https://tiles.openfreemap.org",
  "https://*.tile.opentopomap.org",
  "https://tiles.maps.eox.at",
  "https://demotiles.maplibre.org",
];
const IMAGERY_HOSTS = [
  "https://planetarycomputer.microsoft.com",
  "https://*.blob.core.windows.net",
];

function contentSecurityPolicy(dev = process.env.NODE_ENV !== "production"): string {
  return [
    "default-src 'self'",
    `script-src 'self' 'unsafe-inline'${dev ? " 'unsafe-eval'" : ""}`,
    "style-src 'self' 'unsafe-inline'",
    `img-src 'self' data: blob: ${[API_ORIGIN, ...TILE_HOSTS, ...IMAGERY_HOSTS].join(" ")}`,
    `connect-src 'self' ${[API_ORIGIN, "https://nominatim.openstreetmap.org", ...TILE_HOSTS, ...IMAGERY_HOSTS].join(" ")}`,
    "font-src 'self' data:",
    "worker-src 'self' blob:",
    "manifest-src 'self'",
    "object-src 'none'",
    "base-uri 'self'",
    "form-action 'self'",
    "frame-ancestors 'self'",
    ...(HTTPS ? ["upgrade-insecure-requests"] : []),
  ].join("; ");
}

const nextConfig: NextConfig = {
  // The container image sets NEXT_OUTPUT=standalone to ship only the traced server files;
  // Vercel and `next start` keep the default output.
  output: process.env.NEXT_OUTPUT === "standalone" ? "standalone" : undefined,
  reactStrictMode: true,
  poweredByHeader: false,
  // CI runs `pnpm typecheck` as its own step just before `next build`; NEXT_CHECKS_DONE=1 stops
  // the build repeating it. Every other build (Vercel, Docker) keeps it. Since Next.js 16 the build
  // no longer lints at all: `pnpm lint` (ESLint CLI) is the only lint step.
  typescript: { ignoreBuildErrors: process.env.NEXT_CHECKS_DONE === "1" },
  experimental: {
    optimizePackageImports: ["lucide-react", "framer-motion", "recharts", "@tanstack/react-query"],
  },
  images: {
    remotePatterns: [
      {
        protocol: "https",
        hostname: "planetarycomputer.microsoft.com",
      },
      {
        protocol: "https",
        hostname: "*.blob.core.windows.net",
      },
    ],
  },
  async headers() {
    return [
      {
        source: "/(.*)",
        headers: [
          { key: "X-Content-Type-Options", value: "nosniff" },
          { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
          { key: "Permissions-Policy", value: "geolocation=(self), camera=(self)" },
          { key: "X-Frame-Options", value: "SAMEORIGIN" },
          { key: "Content-Security-Policy", value: contentSecurityPolicy() },
          { key: "Cross-Origin-Opener-Policy", value: "same-origin" },
          ...(HTTPS
            ? [{ key: "Strict-Transport-Security", value: "max-age=31536000; includeSubDomains" }]
            : []),
        ],
      },
      {
        source: "/map-styles/(.*)",
        headers: [{ key: "Cache-Control", value: "public, max-age=31536000, immutable" }],
      },
    ];
  },
};

export default nextConfig;
