"""SceneCut: the raw, clipped Sentinel-2 windows for one area of interest.

Fetching and science are split on purpose. The network layer produces a
:class:`SceneCut` (integer DNs exactly as delivered, their grids, and the
STAC metadata). Everything after that (reflectance, masks, indices, score)
must be a pure function of the SceneCut.

The same object is what a golden reference scene stores on disk, so the
Earth Truth suite re-runs the production science offline, on exactly the
bytes production received.

On-disk format (``<name>.npz`` + ``<name>.json``):
    npz: one uint16 array per band key (``B02`` … ``SCL``)
    json: item id, selected STAC properties, AOI geometry, per-band grid
          (shape, affine, CRS WKT) and a SHA-256 over the npz arrays.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
from affine import Affine
from rasterio.crs import CRS

REFLECTANCE_BANDS: tuple[str, ...] = ("B02", "B03", "B04", "B05", "B08", "B11")
ALL_BANDS: tuple[str, ...] = (*REFLECTANCE_BANDS, "SCL")
FRIENDLY = {
    "B02": "blue",
    "B03": "green",
    "B04": "red",
    "B05": "red_edge",
    "B08": "nir",
    "B11": "swir",
}
KEPT_PROPERTIES = (
    "datetime",
    "platform",
    "eo:cloud_cover",
    "s2:processing_baseline",
    "s2:mgrs_tile",
    "s2:water_percentage",
    "s2:nodata_pixel_percentage",
)
FORMAT_VERSION = 1


@dataclass(frozen=True, slots=True)
class Grid:
    """Shape, affine transform and CRS of one raster window."""

    shape: tuple[int, int]
    transform: Affine
    crs: CRS


@dataclass(slots=True)
class SceneCut:
    """Raw DN windows for one scene and one AOI."""

    item_id: str
    properties: dict[str, Any]
    geometry: dict[str, Any]
    dn: dict[str, np.ndarray]
    grids: dict[str, Grid]
    meta: dict[str, Any] = field(default_factory=dict)

    @property
    def target_grid(self) -> Grid:
        """The finest grid among the bands (10 m for Sentinel-2)."""
        return min(self.grids.values(), key=lambda g: abs(g.transform.a))

    def digest(self) -> str:
        """SHA-256 over band names, shapes, dtypes and bytes (order-stable)."""
        h = hashlib.sha256()
        for key in sorted(self.dn):
            arr = np.ascontiguousarray(self.dn[key])
            h.update(key.encode())
            h.update(str(arr.shape).encode())
            h.update(str(arr.dtype).encode())
            h.update(arr.tobytes())
        return h.hexdigest()

    # --------------------------------------------------------------- io
    def save(self, base: Path) -> Path:
        base.parent.mkdir(parents=True, exist_ok=True)
        # numpy's stubs type the keyword arrays like its allow_pickle flag; the call is correct.
        savez: Any = np.savez_compressed
        savez(base.with_suffix(".npz"), **self.dn)
        sidecar = {
            "format_version": FORMAT_VERSION,
            "item_id": self.item_id,
            "properties": {k: self.properties.get(k) for k in KEPT_PROPERTIES},
            "geometry": self.geometry,
            "grids": {
                k: {
                    "shape": list(g.shape),
                    "transform": list(g.transform)[:6],
                    "crs": g.crs.to_wkt(),
                }
                for k, g in self.grids.items()
            },
            "sha256": self.digest(),
            "meta": self.meta,
        }
        path = base.with_suffix(".json")
        path.write_text(json.dumps(sidecar, indent=2, sort_keys=True) + "\n")
        return path

    @classmethod
    def load(cls, base: Path, *, verify: bool = True) -> SceneCut:
        sidecar = json.loads(base.with_suffix(".json").read_text())
        if sidecar.get("format_version") != FORMAT_VERSION:
            raise ValueError(f"{base}: unsupported golden format {sidecar.get('format_version')}")
        with np.load(base.with_suffix(".npz")) as npz:
            dn = {k: npz[k] for k in npz.files}
        grids = {
            k: Grid(
                shape=tuple(v["shape"]),
                transform=Affine(*v["transform"]),
                crs=CRS.from_wkt(v["crs"]),
            )
            for k, v in sidecar["grids"].items()
        }
        cut = cls(
            item_id=sidecar["item_id"],
            properties=sidecar["properties"],
            geometry=sidecar["geometry"],
            dn=dn,
            grids=grids,
            meta=sidecar.get("meta", {}),
        )
        if verify and cut.digest() != sidecar["sha256"]:
            raise ValueError(f"{base}: golden data does not match its recorded SHA-256")
        return cut
