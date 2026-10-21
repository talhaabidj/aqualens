import Link from "next/link";

import { Logo } from "@/components/chrome/logo";

const COLUMNS = [
  {
    title: "Product",
    links: [
      { href: "/monitor", label: "New assessment" },
      { href: "/dashboard", label: "Open the app" },
      { href: "/verified", label: "Verified science" },
      { href: "/methodology", label: "Methodology" },
      { href: "/changelog", label: "Changelog" },
    ],
  },
  {
    title: "Project",
    links: [
      { href: "/about", label: "About" },
      { href: "/limitations", label: "Limitations" },
      {
        href: "https://gitlab.com/gitlab-ai-hackathon/transcend-october-2026/40568541/aqualens",
        label: "Source code",
      },
    ],
  },
  {
    title: "Data",
    links: [
      {
        href: "https://planetarycomputer.microsoft.com/dataset/sentinel-2-l2a",
        label: "Sentinel-2 L2A",
      },
      { href: "https://global-surface-water.appspot.com", label: "JRC Global Surface Water" },
      { href: "https://www.openstreetmap.org/copyright", label: "OpenStreetMap" },
      { href: "https://openfreemap.org", label: "OpenFreeMap" },
    ],
  },
];

export function Footer() {
  return (
    <footer className="border-t border-border bg-surface-1">
      <div className="container py-12">
        <div className="grid grid-cols-1 gap-10 lg:grid-cols-[1.4fr_3fr]">
          <div className="space-y-3">
            <Logo />
            <p className="max-w-sm text-sm text-muted-foreground">
              AquaLens shows which water to sample first, from free Sentinel-2 images. Its results
              are advisory, not certified water-safety results.
            </p>
            <p className="eyebrow">© {new Date().getFullYear()} Talha Abid · MIT License</p>
          </div>
          <div className="grid grid-cols-2 gap-8 sm:grid-cols-3">
            {COLUMNS.map((col) => (
              <div key={col.title} className="space-y-3">
                <h2 className="text-2xs font-medium tracking-wider text-muted-foreground uppercase">
                  {col.title}
                </h2>
                <ul className="space-y-2 text-sm">
                  {col.links.map((link) => (
                    <li key={link.href}>
                      <Link
                        href={link.href}
                        className="text-foreground/85 transition-colors hover:text-foreground"
                      >
                        {link.label}
                      </Link>
                    </li>
                  ))}
                </ul>
              </div>
            ))}
          </div>
        </div>
        <div className="mt-10 border-t border-border pt-6 text-xs text-muted-foreground">
          Sentinel-2 imagery © European Union, contains modified Copernicus Sentinel data accessed
          via the Microsoft Planetary Computer. Base map © OpenStreetMap contributors (ODbL 1.0) via
          OpenFreeMap and OpenMapTiles; satellite base map Sentinel-2 cloudless 2016 by EOX (CC BY
          4.0).
        </div>
      </div>
    </footer>
  );
}
