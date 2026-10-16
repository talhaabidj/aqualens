import type { MetadataRoute } from "next";

/** Web app manifest: AquaLens installs to a phone or desktop and opens on the dashboard. */
export default function manifest(): MetadataRoute.Manifest {
  return {
    name: "AquaLens: satellite water-quality screening",
    short_name: "AquaLens",
    description:
      "Which water to sample first: Sentinel-2 screening of lakes and reservoirs, with a confidence beside every score.",
    start_url: "/dashboard",
    scope: "/",
    display: "standalone",
    background_color: "#0b0e14",
    theme_color: "#0b0e14",
    categories: ["utilities", "science", "weather"],
    icons: [
      { src: "/icons/icon-192.png", sizes: "192x192", type: "image/png", purpose: "any" },
      { src: "/icons/icon-512.png", sizes: "512x512", type: "image/png", purpose: "any" },
      {
        src: "/icons/icon-maskable-512.png",
        sizes: "512x512",
        type: "image/png",
        purpose: "maskable",
      },
    ],
  };
}
