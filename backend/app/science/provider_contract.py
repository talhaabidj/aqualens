"""Data provider contract: does Planetary Computer still deliver what AquaLens's science assumes?

AquaLens reads Sentinel-2 L2A digital numbers (DN) from Microsoft Planetary Computer. Its science
depends on a few facts about those files that the provider can change without notice, as it did
when ESA's processing baseline 04.00 added an offset in 2022 (issue #1). This module checks those
facts on the scene Upstream Watch reads for each watched lake, every day:

``baseline_matches_metadata``
    The catalogue's ``s2:processing_baseline`` equals ``PROCESSING_BASELINE`` in ESA's own product
    metadata (``MTD_MSIL2A.xml``). AquaLens chooses the offset from the catalogue value.
``offset_matches_baseline``
    Every ``BOA_ADD_OFFSET`` in that metadata equals the offset AquaLens applies for that baseline
    (``boa_add_offset_dn``): -1000 DN from 04.00, none before.
``nodata_declared``
    Each band file read declares no-data = 0 in its GeoTIFF header (tag 42113, ``GDAL_NODATA``).
    Tools that trust the header count empty pixels as real data when it is missing.
``nodata_pixels_unscored``
    No empty pixel (DN 0) reached AquaLens's scoring. AquaLens masks DN 0 itself, so this holds
    whatever the header says; if it ever fails, AquaLens results are affected.
``one_copy_per_acquisition`` (information)
    The catalogue holds one item per acquisition. Reprocessed copies of the same acquisition can
    carry a different offset; AquaLens applies the offset of the copy it read.
``scale_offset_published`` (information)
    The STAC item publishes scale and offset (``raster:bands``), so generic tools can convert DN.
    Planetary Computer does not (microsoft/PlanetaryComputer#134, open since November 2022).

Verification only: nothing here feeds a score, a level or an alert. The pure checks take plain
values and are tested offline; the readers at the bottom need the network.
"""

from __future__ import annotations

import struct
import urllib.request
import xml.etree.ElementTree as ET
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass
from functools import partial
from typing import Any

import numpy as np

BREAK = "break"
INFO = "info"

UPSTREAM_OFFSET_ISSUE = "https://github.com/microsoft/PlanetaryComputer/issues/134"
GDAL_NODATA_TAG = 42113
HEADER_BYTES = 65536
"""Bytes read from the start of a COG; its first IFD and the tag values it points to fit in it."""

CONTRACT_BANDS = ("B04", "B08", "SCL")
"""Band files whose headers are read: one 10 m reflectance band, NIR, and the 20 m class layer."""


@dataclass(frozen=True, slots=True)
class ContractCheck:
    """One clause of the provider contract, checked on one scene."""

    name: str
    passed: bool
    severity: str
    """``break`` (the provider no longer delivers what AquaLens assumes) or ``info``."""
    observed: str
    expected: str
    affects_aqualens: bool
    """True only when AquaLens's own results are wrong because of this clause."""
    detail: str
    unread: bool = False
    """The clause could not be read on this scene: neither a pass nor a break."""
    examined: int | None = None
    """How many cases the clause actually tested on this scene (empty pixels for
    ``nodata_pixels_unscored``); None where the count does not apply. A pass with 0 examined
    shows no fault but did not exercise the behaviour."""

    def as_dict(self) -> dict[str, object]:
        return asdict(self)


# ---------------------------------------------------------------------------------------- parsing


def parse_product_metadata(xml_text: str) -> dict[str, Any]:
    """``{"baseline": "05.13" | None, "offsets": {band_id: dn}}`` from ESA's ``MTD_MSIL2A.xml``.

    Element names are matched without namespaces, because the namespace URI changes between
    product versions. Bands without an offset element are absent from ``offsets``. O(elements).
    """
    root = ET.fromstring(xml_text)
    baseline: str | None = None
    offsets: dict[str, int] = {}
    for el in root.iter():
        tag = el.tag.rsplit("}", 1)[-1]
        if tag == "PROCESSING_BASELINE" and baseline is None and el.text:
            baseline = el.text.strip()
        elif tag == "BOA_ADD_OFFSET" and el.text and el.text.strip():
            offsets[str(el.attrib.get("band_id", len(offsets)))] = int(float(el.text.strip()))
    return {"baseline": baseline, "offsets": offsets}


def gdal_nodata(header: bytes) -> str | None:
    """The ``GDAL_NODATA`` value in a TIFF or BigTIFF's first IFD, or None when the tag is absent.

    Reads the raw header so the answer does not depend on how GDAL or rasterio interpret it.
    Raises ``ValueError`` when ``header`` is not a TIFF or is too short. O(tags in the IFD).
    """
    if header[:2] not in (b"II", b"MM"):
        raise ValueError("not a TIFF header")
    bo = "<" if header[:2] == b"II" else ">"
    magic = struct.unpack(bo + "H", header[2:4])[0]
    if magic == 43:  # BigTIFF: 8-byte offsets, 20-byte entries
        ifd = struct.unpack(bo + "Q", header[8:16])[0]
        count = struct.unpack(bo + "Q", header[ifd : ifd + 8])[0]
        first, size, entry, inline = ifd + 8, 20, "HHQQ", 8
    elif magic == 42:
        ifd = struct.unpack(bo + "I", header[4:8])[0]
        count = struct.unpack(bo + "H", header[ifd : ifd + 2])[0]
        first, size, entry, inline = ifd + 2, 12, "HHII", 4
    else:
        raise ValueError(f"unknown TIFF magic {magic}")
    if first + count * size > len(header):
        raise ValueError("header too short for its first IFD")
    for i in range(count):
        tag, _typ, n, value = struct.unpack(
            bo + entry, header[first + i * size : first + (i + 1) * size]
        )
        if tag != GDAL_NODATA_TAG:
            continue
        if n <= inline:  # the ASCII value is stored in the entry itself
            raw = struct.pack(bo + ("Q" if inline == 8 else "I"), value)[:n]
        else:
            if value + n > len(header):
                raise ValueError("GDAL_NODATA value lies beyond the bytes read")
            raw = header[value : value + n]
        return raw.rstrip(b"\x00").decode("ascii").strip()
    return None


# ----------------------------------------------------------------------------------- pure checks


def check_baseline(catalogue: str | None, metadata: str | None) -> ContractCheck:
    """The catalogue baseline must equal ESA's metadata baseline."""
    ok = catalogue is not None and catalogue == metadata
    return ContractCheck(
        name="baseline_matches_metadata",
        passed=ok,
        severity=BREAK,
        observed=f"catalogue {catalogue}, ESA metadata {metadata}",
        expected="the same baseline in both",
        affects_aqualens=not ok,
        detail=(
            "AquaLens picks the offset from the catalogue baseline"
            if ok
            else "AquaLens picks the offset from the catalogue baseline, which ESA's metadata contradicts"
        ),
    )


def check_offset(applied_dn: float, offsets: dict[str, int]) -> ContractCheck:
    """ESA's declared offset must equal the one AquaLens applies, on every band.

    ``applied_dn`` is ``boa_add_offset_dn`` for the item (-1000 or 0); ``offsets`` comes from
    :func:`parse_product_metadata`. No declared offsets is consistent with an applied offset of 0.
    """
    declared = sorted(set(offsets.values()))
    if not offsets:
        ok = applied_dn == 0
        observed = "no BOA_ADD_OFFSET in ESA metadata"
    else:
        ok = declared == [int(applied_dn)]
        observed = f"BOA_ADD_OFFSET {declared} DN on {len(offsets)} bands"
    return ContractCheck(
        name="offset_matches_baseline",
        passed=ok,
        severity=BREAK,
        observed=observed,
        expected=f"{int(applied_dn)} DN (the offset AquaLens applies for this baseline)",
        affects_aqualens=not ok,
        detail=(
            "AquaLens's reflectance uses the offset ESA declares"
            if ok
            else "AquaLens's reflectance would be shifted by the difference"
        ),
    )


def check_nodata_declared(tags: dict[str, str | None]) -> ContractCheck:
    """Every band file read must declare no-data = 0 in its header."""
    missing = sorted(band for band, value in tags.items() if value != "0")
    ok = bool(tags) and not missing
    shown = ", ".join(f"{b} {tags[b] if tags[b] is not None else 'none'}" for b in sorted(tags))
    return ContractCheck(
        name="nodata_declared",
        passed=ok,
        severity=BREAK,
        observed=f"GDAL_NODATA: {shown}" if tags else "no band header could be read",
        expected="GDAL_NODATA 0 on every band file",
        affects_aqualens=False,
        detail=(
            "tools that trust the file header see empty pixels as data"
            if missing
            else "empty pixels are marked in the files"
        ),
    )


def nodata_clause(tags: dict[str, str | None]) -> ContractCheck:
    """``nodata_declared`` when every band in :data:`CONTRACT_BANDS` was read; unread otherwise,
    because a band whose header was not read is not a pass."""
    missing = [b for b in CONTRACT_BANDS if b not in tags]
    if missing:
        return _unread("nodata_declared", RuntimeError(f"header not read: {missing}"))
    return check_nodata_declared(tags)


def check_nodata_unscored(raw_zero: np.ndarray, valid: np.ndarray) -> ContractCheck:
    """No pixel with DN 0 (empty) may be valid for scoring. Both arrays on the scoring grid. O(n)."""
    leaked = int(np.count_nonzero(raw_zero & valid))
    empty = int(np.count_nonzero(raw_zero))
    return ContractCheck(
        name="nodata_pixels_unscored",
        passed=leaked == 0,
        severity=BREAK,
        observed=f"{leaked} of {empty} empty pixels in the lake window reached scoring",
        expected="0",
        affects_aqualens=leaked > 0,
        detail="AquaLens masks DN 0 itself, independent of the file header",
        examined=empty,
    )


def check_single_copy(copies: dict[str, str], used: str) -> ContractCheck:
    """One catalogue item per acquisition. ``copies`` maps item id -> baseline; ``used`` is read."""
    shown = ", ".join(f"{i} ({b})" for i, b in sorted(copies.items()))
    return ContractCheck(
        name="one_copy_per_acquisition",
        passed=len(copies) <= 1,
        severity=INFO,
        observed=f"{len(copies)} item(s): {shown}" if copies else "not checked",
        expected="1 item",
        affects_aqualens=False,
        detail=f"AquaLens read {used} and applied that copy's own offset",
    )


def check_scale_published(item: dict[str, Any]) -> ContractCheck:
    """The item's reflectance assets publish ``raster:bands`` scale and offset."""
    assets = item.get("assets") or {}
    published = [
        k
        for k in ("B04", "B08")
        if any("offset" in b for b in (assets.get(k) or {}).get("raster:bands") or [])
    ]
    ok = len(published) == 2
    return ContractCheck(
        name="scale_offset_published",
        passed=ok,
        severity=INFO,
        observed="raster:bands with scale/offset" if ok else "no raster:bands scale/offset",
        expected="raster:bands scale 0.0001 and the baseline's offset",
        affects_aqualens=False,
        detail=(
            "AquaLens reads the offset from the baseline, not from the item; known upstream gap "
            f"{UPSTREAM_OFFSET_ISSUE}"
        ),
    )


def breaks(checks: list[ContractCheck]) -> list[ContractCheck]:
    """The failing clauses of severity ``break`` (an unread clause is not a break)."""
    return [c for c in checks if not c.passed and not c.unread and c.severity == BREAK]


# --------------------------------------------------------------------------------- network reads


def read_header(href: str) -> bytes:  # pragma: no cover - network
    """The first :data:`HEADER_BYTES` of a (signed) COG, by an HTTP range request."""
    req = urllib.request.Request(href, headers={"Range": f"bytes=0-{HEADER_BYTES - 1}"})
    with urllib.request.urlopen(req, timeout=60) as resp:
        # At most HEADER_BYTES, also when a server ignores Range and sends the whole file.
        return bytes(resp.read(HEADER_BYTES))


def read_text(href: str) -> str:  # pragma: no cover - network
    with urllib.request.urlopen(href, timeout=60) as resp:
        return bytes(resp.read()).decode("utf-8", "replace")


def same_acquisition(item: Any, client: Any) -> dict[str, str]:  # pragma: no cover - network
    """Catalogue items of the same platform, tile and sensing time: id -> baseline."""
    props = item.properties
    found = client.search(
        collections=["sentinel-2-l2a"],
        datetime=props["datetime"],
        query={"s2:mgrs_tile": {"eq": props.get("s2:mgrs_tile")}},
        max_items=10,
    ).items()
    return {
        i.id: str(i.properties.get("s2:processing_baseline"))
        for i in found
        if i.properties.get("platform") == props.get("platform")
    }


_SOURCES: dict[str, dict[str, Any]] = {}
"""Provider sources already read in this run, by item id: lakes that share a scene read it once.
Only complete reads are kept, and Upstream Watch clears it at the start of every run."""


def read_sources(item: Any, client: Any) -> dict[str, Any]:  # pragma: no cover - network
    """ESA metadata, the band headers and the same-acquisition search for one signed item, read
    concurrently (they are independent HTTP reads) and once per item per run. A read that fails
    holds its exception, so each clause can report itself unread, and the item is read again by
    the next lake that shares it."""
    if item.id in _SOURCES:
        return _SOURCES[item.id]
    jobs: dict[str, Callable[[], Any]] = {
        "metadata": lambda: read_text(item.assets["product-metadata"].href),
        "copies": lambda: same_acquisition(item, client),
        **{band: partial(_header_of, item, band) for band in CONTRACT_BANDS},
    }
    with ThreadPoolExecutor(max_workers=len(jobs)) as pool:
        futures = {key: pool.submit(job) for key, job in jobs.items()}
    out: dict[str, Any] = {}
    for key, future in futures.items():
        try:
            out[key] = future.result()
        except Exception as exc:  # kept, so the clause reads as unread
            out[key] = exc
    if not any(isinstance(value, Exception) for value in out.values()):
        _SOURCES[item.id] = out  # only a complete read is reused; a failed one is read again
    return out


def _header_of(item: Any, band: str) -> bytes:  # pragma: no cover - network
    return read_header(item.assets[band].href)


def contract_from_sources(
    properties: dict[str, Any],
    item: dict[str, Any],
    item_id: str,
    sources: dict[str, Any],
    zero: np.ndarray | Exception,
    valid: np.ndarray,
) -> list[ContractCheck]:
    """All clauses from what :func:`read_sources` returned (a value, or the exception of a failed
    read) and the empty-pixel mask on the scoring grid. Pure: tested offline. Each clause is read
    independently: one unreadable source never hides the others. O(pixels) for the mask."""
    from app.services.satellite.planetary_provider import boa_add_offset_dn

    checks: list[ContractCheck] = []
    try:
        if isinstance(sources.get("metadata"), Exception):
            raise sources["metadata"]
        meta = parse_product_metadata(str(sources["metadata"]))
    except Exception as exc:  # evidence only: both metadata clauses are reported unread
        checks.append(_unread("baseline_matches_metadata", exc))
        checks.append(_unread("offset_matches_baseline", exc))
    else:
        checks.append(check_baseline(properties.get("s2:processing_baseline"), meta["baseline"]))
        try:
            checks.append(check_offset(boa_add_offset_dn(properties), meta["offsets"]))
        except Exception as exc:
            checks.append(_unread("offset_matches_baseline", exc))
    tags: dict[str, str | None] = {}
    for band in CONTRACT_BANDS:
        try:
            header = sources.get(band)
            if header is None or isinstance(header, Exception):
                continue
            tags[band] = gdal_nodata(header)
        except Exception:
            continue
    checks.append(nodata_clause(tags))
    if isinstance(zero, Exception):
        checks.append(_unread("nodata_pixels_unscored", zero))
    else:
        try:
            checks.append(check_nodata_unscored(np.asarray(zero, dtype=bool), valid))
        except Exception as exc:
            checks.append(_unread("nodata_pixels_unscored", exc))
    copies = sources.get("copies")
    if isinstance(copies, dict):
        checks.append(check_single_copy(copies, item_id))
    else:
        reason = copies if isinstance(copies, Exception) else RuntimeError("not read")
        checks.append(_unread("one_copy_per_acquisition", reason, INFO))
    checks.append(check_scale_published(item))
    return checks


def check_scene(
    item: Any, cut: Any, stack: Any, client: Any
) -> list[ContractCheck]:  # pragma: no cover - network
    """All clauses for one signed item, the cut AquaLens read from it and the stack it scored."""
    from app.services.satellite.planetary_provider import align_to_grid

    zero: np.ndarray | Exception
    try:
        zero = np.asarray(
            align_to_grid(cut.dn["B04"] == 0, cut.grids["B04"], cut.target_grid, False), dtype=bool
        )
    except Exception as exc:
        zero = exc
    return contract_from_sources(
        item.properties, item.to_dict(), item.id, read_sources(item, client), zero, stack.valid_mask
    )


def _unread(name: str, exc: Exception, severity: str = BREAK) -> ContractCheck:
    """A clause that could not be read: reported as unread, never as a pass or a break."""
    return ContractCheck(
        name=name,
        passed=False,
        severity=severity,
        observed=f"not read: {type(exc).__name__}",
        expected="—",
        affects_aqualens=False,
        detail=f"not read: {exc}"[:200],
        unread=True,
    )
