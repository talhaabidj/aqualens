import { getVersion, setWorkerUrl } from "maplibre-gl";

let configured = false;

/**
 * Point MapLibre at its tile worker, copied to public/ by scripts/copy-maplibre-worker.mjs for
 * the installed version (MapLibre 6 cannot find it inside a bundle). Call before creating a map.
 */
export function configureMaplibre(): void {
  if (configured) return;
  setWorkerUrl(`/maplibre/${getVersion()}/maplibre-gl-worker.mjs`);
  configured = true;
}
