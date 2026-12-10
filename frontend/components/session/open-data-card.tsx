"use client";

import { Database, FileJson, FileSpreadsheet, Map as MapIcon, Sheet } from "lucide-react";

import { Card, CardContent } from "@/components/ui/card";
import { api, openOwnedFile } from "@/lib/api-client";
import type { UUID } from "@/lib/api-types";

/**
 * Open data for researchers and reporting: this assessment as a STAC Item (traceable to its
 * Sentinel-2 scene), the lake's assessments as CSV and as GeoJSON for GIS tools, and the whole
 * catalogue.
 */
export function OpenDataCard({ sessionId, waterBodyId }: { sessionId: UUID; waterBodyId: UUID }) {
  const links = [
    { href: api.stacItemUrl(sessionId), label: "This assessment (STAC item)", icon: FileJson },
    {
      href: api.assessmentsCsvUrl(waterBodyId),
      label: "All assessments of this lake (CSV)",
      icon: Sheet,
    },
    {
      href: api.assessmentsGeojsonUrl(waterBodyId),
      label: "All assessments of this lake (GeoJSON, for QGIS or ArcGIS)",
      icon: MapIcon,
    },
    {
      href: api.gemsCsvUrl(waterBodyId),
      label: "Earth-observation indicators, GEMS/Water format (CSV, for SDG 6.3.2 Level 2)",
      icon: FileSpreadsheet,
    },
    { href: api.stacCatalogUrl(), label: "Full catalogue (STAC)", icon: Database },
  ];
  return (
    <Card>
      <CardContent className="space-y-3 p-5">
        <p className="eyebrow">Open data</p>
        <ul className="space-y-2 text-sm">
          {links.map(({ href, label, icon: Icon }) => (
            <li key={href}>
              <a
                href={href}
                target="_blank"
                rel="noreferrer"
                className="inline-flex items-center gap-2 text-foreground/85 underline-offset-2 hover:text-foreground hover:underline"
                onClick={(event) => {
                  event.preventDefault();
                  void openOwnedFile(href);
                }}
              >
                <Icon className="size-4 shrink-0 text-muted-foreground" aria-hidden />
                {label}
              </a>
            </li>
          ))}
        </ul>
        <p className="text-2xs text-muted-foreground">
          STAC is the open catalogue standard for Earth-observation data; every item links to its
          source Sentinel-2 scene.
        </p>
      </CardContent>
    </Card>
  );
}
