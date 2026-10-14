import { loadEnvConfig } from "@next/env";
import type { NextConfig } from "next";
import path from "node:path";

const cwd = process.cwd();
const envDirectory = path.basename(cwd) === "frontend" ? path.resolve(cwd, "..") : cwd;
loadEnvConfig(envDirectory);

const nextConfig: NextConfig = {
  // The container image sets NEXT_OUTPUT=standalone to ship only the traced server files;
  // Vercel and `next start` keep the default output.
  output: process.env.NEXT_OUTPUT === "standalone" ? "standalone" : undefined,
  reactStrictMode: true,
  poweredByHeader: false,
  // CI runs `pnpm typecheck` and `pnpm lint` as their own steps just before `next build`;
  // NEXT_CHECKS_DONE=1 stops the build repeating them. Every other build (Vercel, Docker) keeps them.
  eslint: { ignoreDuringBuilds: process.env.NEXT_CHECKS_DONE === "1" },
  typescript: { ignoreBuildErrors: process.env.NEXT_CHECKS_DONE === "1" },
  experimental: {
    optimizePackageImports: [
      "lucide-react",
      "framer-motion",
      "recharts",
      "@tanstack/react-query",
    ],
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
