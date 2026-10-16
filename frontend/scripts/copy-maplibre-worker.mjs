// MapLibre GL 6 is ESM-only and starts its tile worker from a separate file, which the bundler
// does not emit. Copy the installed version's worker to public/maplibre/<version>/ (gitignored),
// where lib/maplibre.ts points MapLibre at it; older versions' copies are removed. Runs before
// `next dev` and `next build`, so the served worker always matches the installed library.
import { copyFileSync, mkdirSync, readdirSync, readFileSync, rmSync } from "node:fs";
import { createRequire } from "node:module";
import path from "node:path";

const require = createRequire(import.meta.url);
const pkgPath = require.resolve("maplibre-gl/package.json");
const { version } = JSON.parse(readFileSync(pkgPath, "utf8"));
const root = path.join(process.cwd(), "public", "maplibre");

mkdirSync(path.join(root, version), { recursive: true });
copyFileSync(
  path.join(path.dirname(pkgPath), "dist", "maplibre-gl-worker.mjs"),
  path.join(root, version, "maplibre-gl-worker.mjs"),
);
for (const entry of readdirSync(root)) {
  if (entry !== version) rmSync(path.join(root, entry), { recursive: true, force: true });
}
console.log(`maplibre-gl ${version}: worker copied to public/maplibre/${version}/`);
