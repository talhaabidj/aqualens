// Regenerates the vendored basemap styles in public/map-styles/ from keyless, open sources.
//
//   street     OpenFreeMap "Liberty" (OpenMapTiles schema, OpenStreetMap data, ODbL) — vendored
//              as-is so the app never depends on the style endpoint at runtime.
//   satellite  Sentinel-2 cloudless 2016 by EOX (CC BY 4.0, commercial use allowed) with the
//              OpenFreeMap place and water labels restyled for imagery.
//
// No API keys, no usage caps. Run after an upstream style change:  node scripts/build-map-styles.mjs
import { writeFile } from "node:fs/promises";

const LIBERTY = "https://tiles.openfreemap.org/styles/liberty";
const OUT = new URL("../public/map-styles/", import.meta.url);

const S2_CLOUDLESS = {
  type: "raster",
  tiles: ["https://tiles.maps.eox.at/wmts/1.0.0/s2cloudless_3857/default/g/{z}/{y}/{x}.jpg"],
  tileSize: 256,
  maxzoom: 15,
  attribution:
    '<a href="https://s2maps.eu">Sentinel-2 cloudless</a> by EOX IT Services GmbH ' +
    "(contains modified Copernicus Sentinel data 2016, " +
    '<a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>)',
};

// Labels worth keeping over imagery: water features first (this is a water product), then places.
const SATELLITE_LABELS = new Set([
  "waterway_line_label",
  "water_name_point_label",
  "water_name_line_label",
  "label_other",
  "label_village",
  "label_town",
  "label_state",
  "label_city",
  "label_city_capital",
  "label_country_3",
  "label_country_2",
  "label_country_1",
]);

function imageryLabel(layer) {
  const water = layer["source-layer"] === "water_name" || layer["source-layer"] === "waterway";
  return {
    ...layer,
    paint: {
      ...layer.paint,
      "text-color": water ? "#c9f1f7" : "#ffffff",
      "text-halo-color": "rgba(4, 12, 24, 0.85)",
      "text-halo-width": 1.4,
      "text-halo-blur": 0.4,
    },
  };
}

const liberty = await (await fetch(LIBERTY)).json();

const street = { ...liberty, name: "AquaLens street (OpenFreeMap Liberty)" };

const satellite = {
  version: 8,
  name: "AquaLens satellite (Sentinel-2 cloudless + OpenFreeMap labels)",
  glyphs: liberty.glyphs,
  sprite: liberty.sprite,
  sources: { sentinel2: S2_CLOUDLESS, openmaptiles: liberty.sources.openmaptiles },
  layers: [
    { id: "background", type: "background", paint: { "background-color": "#0b1024" } },
    { id: "sentinel2", type: "raster", source: "sentinel2" },
    ...liberty.layers.filter((l) => SATELLITE_LABELS.has(l.id)).map(imageryLabel),
  ],
};

for (const [name, style] of [
  ["basemap-street.json", street],
  ["basemap-satellite.json", satellite],
]) {
  await writeFile(new URL(name, OUT), JSON.stringify(style) + "\n");
  console.log(`wrote public/map-styles/${name} (${style.layers.length} layers)`);
}
