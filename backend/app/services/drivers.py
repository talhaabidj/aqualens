"""Physical drivers around a satellite assessment: rainfall, water temperature and land use.

These are independent lines of evidence with a physical reason to matter. They explain and
qualify an assessment; they never change its score (the hazard comes from the water's optics).

* **Rainfall** in the 7 days before the scene, from NASA POWER daily point data
  (``PRECTOTCORR``, bias-corrected MERRA-2/GEOS precipitation; public domain, no key; ~4-day
  latency). Heavy rain washes soil and nutrients into lakes and raises turbidity for days.
* **Water surface temperature** from the Landsat 8/9 Collection 2 Level-2 scene closest in time
  (``lwir11``, Kelvin = DN x 0.00341802 + 149.0), over pixels Landsat's own QA flags as clear
  water, eroded 2 pixels (60 m) from the shore because the thermal band is natively 100 m.
  Cyanobacteria out-compete other algae in warm water (above ~25 degC; Paerl & Huisman 2008).
* **Land use around the water** from ESA WorldCover 2021 (10 m, v200; CC BY 4.0): the share of
  cropland and built-up land in a 1 km ring around the water body. Fertiliser runoff and
  wastewater are the main nutrient sources that feed algae (Carpenter et al. 1998).

Each source fails independently: a missing driver is reported, never fatal.
"""

from __future__ import annotations

import logging
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Any

import httpx
import numpy as np
import planetary_computer
from pyproj import Transformer
from pystac_client import Client
from rasterio.features import geometry_mask
from shapely.geometry import shape

from app.core.config import get_settings
from app.science.fetch import _read_window, geometry_bounds
from app.services.surface_water import erode
from app.utils.geo import reproject

LOGGER = logging.getLogger(__name__)

POWER_URL = "https://power.larc.nasa.gov/api/temporal/daily/point"
POWER_FILL = -999.0
RAIN_DAYS = 7
HEAVY_WEEK_MM = 50.0
HEAVY_DAY_MM = 25.0

LANDSAT = "landsat-c2-l2"
ST_SCALE, ST_OFFSET = 0.00341802, 149.0
KELVIN = 273.15
# QA_PIXEL bits (Landsat C2): 0 fill, 1 dilated cloud, 2 cirrus, 3 cloud, 4 cloud shadow, 5 snow, 7 water.
QA_BAD = (1 << 0) | (1 << 1) | (1 << 2) | (1 << 3) | (1 << 4) | (1 << 5)
QA_WATER = 1 << 7
WORLDCOVER = "esa-worldcover"
WORLDCOVER_CLASSES: dict[int, str] = {
    10: "tree cover", 20: "shrubland", 30: "grassland", 40: "cropland", 50: "built-up",
    60: "bare or sparse vegetation", 70: "snow and ice", 80: "permanent water",
    90: "herbaceous wetland", 95: "mangroves", 100: "moss and lichen",
}  # fmt: skip
PRESSURE_CLASSES = (40, 50)  # cropland, built-up: nutrient sources
RING_M = 1000.0
PRESSURE_SHARE = 0.40
MIN_LAND_PIXELS = 100
THERMAL_ERODE_PX = 2
MIN_THERMAL_PIXELS = 9
WARM_C = 25.0
COOL_C = 15.0


@dataclass(frozen=True, slots=True)
class Rainfall:
    end: date
    daily_mm: list[tuple[date, float | None]]
    total_mm: float
    days_with_data: int
    source: str = "NASA POWER daily (PRECTOTCORR), public domain"


@dataclass(frozen=True, slots=True)
class WaterTemperature:
    celsius: float
    celsius_p10: float
    celsius_p90: float
    pixels: int
    scene_id: str
    platform: str
    acquired: date
    days_from_scene: int
    source: str = "Landsat 8/9 Collection 2 Level-2 surface temperature (USGS)"


@dataclass(frozen=True, slots=True)
class LandUse:
    shares: dict[str, float]
    """Share of the land pixels in the ring, per WorldCover class name (water excluded)."""
    pressure_share: float
    """Cropland plus built-up, of the land pixels in the ring."""
    land_pixels: int
    ring_m: float = RING_M
    source: str = "ESA WorldCover 2021 v200 (10 m), CC BY 4.0"


@dataclass(frozen=True, slots=True)
class Note:
    driver: str  # rainfall | temperature | land_use
    level: str  # info | watch
    text: str


@dataclass(slots=True)
class Drivers:
    reference_date: date
    rainfall: Rainfall | None = None
    water_temperature: WaterTemperature | None = None
    land_use: LandUse | None = None
    notes: list[Note] = field(default_factory=list)
    unavailable: dict[str, str] = field(default_factory=dict)
    # Unavailable drivers whose answer is final ("no clear Landsat view" once the window has
    # passed, "no land pixels"): an answer missing only these can be kept. An outage or NASA
    # POWER's lag is never final, so the next request tries again.
    settled: set[str] = field(default_factory=set)
    # Drivers whose source could not be reached: an answer with an outage is never kept.
    outages: set[str] = field(default_factory=set)


# --------------------------------------------------------------------------------------------
# Pure logic (unit-tested)


def parse_power(payload: dict[str, Any], end: date, days: int = RAIN_DAYS) -> Rainfall:
    series = payload["properties"]["parameter"]["PRECTOTCORR"]
    daily: list[tuple[date, float | None]] = []
    for offset in range(days - 1, -1, -1):
        day = end - timedelta(days=offset)
        value = series.get(day.strftime("%Y%m%d"))
        daily.append(
            (day, None if value is None or value <= POWER_FILL else round(float(value), 2))
        )
    present = [mm for _, mm in daily if mm is not None]
    return Rainfall(
        end=end, daily_mm=daily, total_mm=round(sum(present), 1), days_with_data=len(present)
    )


def surface_temperature(
    st_dn: np.ndarray, qa_pixel: np.ndarray, inside: np.ndarray
) -> tuple[float, float, float, int] | None:
    """Median/p10/p90 degC over clear-water pixels inside the AOI, eroded from the shore."""
    clear_water = ((qa_pixel & QA_WATER) != 0) & ((qa_pixel & QA_BAD) == 0) & (st_dn > 0)
    usable = erode(clear_water & inside, THERMAL_ERODE_PX)
    if usable.sum() < MIN_THERMAL_PIXELS:
        return None
    celsius = st_dn[usable].astype(np.float64) * ST_SCALE + ST_OFFSET - KELVIN
    celsius = celsius[(celsius > -5) & (celsius < 45)]  # physically plausible open water
    if celsius.size < MIN_THERMAL_PIXELS:
        return None
    p10, p50, p90 = np.percentile(celsius, [10, 50, 90])
    return round(float(p50), 1), round(float(p10), 1), round(float(p90), 1), int(celsius.size)


def land_use_shares(classes: np.ndarray, ring: np.ndarray) -> LandUse | None:
    """WorldCover class shares over the land pixels of the ring (water and no-data excluded). O(n)."""
    land = ring & (classes > 0) & (classes != 80)
    n = int(land.sum())
    if n < MIN_LAND_PIXELS:
        return None
    values, counts = np.unique(classes[land], return_counts=True)
    shares = {
        WORLDCOVER_CLASSES.get(int(v), f"class {int(v)}"): round(int(c) / n, 3)
        for v, c in zip(values, counts, strict=True)
    }
    pressure = sum(
        int(c) for v, c in zip(values, counts, strict=True) if int(v) in PRESSURE_CLASSES
    )
    return LandUse(
        shares=dict(sorted(shares.items(), key=lambda kv: -kv[1])),
        pressure_share=round(pressure / n, 3),
        land_pixels=n,
    )


def interpret(
    rain: Rainfall | None, temp: WaterTemperature | None, land: LandUse | None = None
) -> list[Note]:
    notes: list[Note] = []
    if rain is not None and rain.days_with_data > 0:
        wettest = max((mm for _, mm in rain.daily_mm if mm is not None), default=0.0)
        if rain.total_mm >= HEAVY_WEEK_MM or wettest >= HEAVY_DAY_MM:
            notes.append(
                Note(
                    "rainfall",
                    "watch",
                    f"Heavy rain before the image ({rain.total_mm:.0f} mm in a week). Runoff carries "
                    "soil and nutrients into the water, so turbidity can stay raised for days.",
                )
            )
        elif rain.total_mm < 1:
            notes.append(
                Note(
                    "rainfall",
                    "info",
                    "A dry week before the image: little runoff reached the water.",
                )
            )
        else:
            notes.append(
                Note(
                    "rainfall",
                    "info",
                    f"Some rain before the image ({rain.total_mm:.0f} mm in a week); runoff is unlikely "
                    "to dominate the signal.",
                )
            )
    if temp is not None:
        if temp.celsius >= WARM_C:
            notes.append(
                Note(
                    "temperature",
                    "watch",
                    f"Warm water ({temp.celsius:.0f} °C). Cyanobacteria out-grow other algae above about "
                    "25 °C, so take any bloom signal seriously.",
                )
            )
        elif temp.celsius <= COOL_C:
            notes.append(
                Note(
                    "temperature",
                    "info",
                    f"Cool water ({temp.celsius:.0f} °C) slows most algal growth.",
                )
            )
        else:
            notes.append(
                Note(
                    "temperature",
                    "info",
                    f"Mild water ({temp.celsius:.0f} °C): warm enough for algae, below the range that "
                    "favours cyanobacteria.",
                )
            )
    if land is not None:
        crop = land.shares.get("cropland", 0.0)
        built = land.shares.get("built-up", 0.0)
        if land.pressure_share >= PRESSURE_SHARE:
            notes.append(
                Note(
                    "land_use",
                    "watch",
                    f"{land.pressure_share:.0%} of the land within 1 km is fields or built-up "
                    f"({crop:.0%} cropland, {built:.0%} built-up). Fertiliser runoff and wastewater "
                    "feed algae, so this water body is under nutrient pressure.",
                )
            )
        else:
            notes.append(
                Note(
                    "land_use",
                    "info",
                    f"Mostly natural land within 1 km ({land.pressure_share:.0%} fields or "
                    "built-up): little nutrient pressure from the surroundings.",
                )
            )
    return notes


# --------------------------------------------------------------------------------------------
# Data access


def rainfall_before(lon: float, lat: float, end: date, days: int = RAIN_DAYS) -> Rainfall:
    start = end - timedelta(days=days - 1)
    params = {
        "parameters": "PRECTOTCORR",
        "community": "AG",
        "longitude": f"{lon:.4f}",
        "latitude": f"{lat:.4f}",
        "start": start.strftime("%Y%m%d"),
        "end": end.strftime("%Y%m%d"),
        "format": "JSON",
    }
    response = httpx.get(POWER_URL, params=params, timeout=20.0)
    response.raise_for_status()
    return parse_power(response.json(), end, days)


def water_temperature_near(
    geometry: dict[str, Any], around: date, *, max_days: int = 16, max_cloud: float = 40.0
) -> WaterTemperature | None:
    client = Client.open(get_settings().pc_stac_url)
    search = client.search(
        collections=[LANDSAT],
        intersects=geometry,
        datetime=f"{around - timedelta(days=max_days)}/{around + timedelta(days=max_days)}",
        query={"eo:cloud_cover": {"lt": max_cloud}, "platform": {"in": ["landsat-8", "landsat-9"]}},
    )
    items = sorted(search.items(), key=lambda it: abs((it.datetime.date() - around).days))
    aoi = shape(geometry)
    bounds = geometry_bounds(geometry)
    for item in items[:3]:  # closest few; most AOIs resolve on the first
        signed = planetary_computer.sign(item)
        st, grid = _read_window(signed.assets["lwir11"].href, bounds)
        qa, _ = _read_window(signed.assets["qa_pixel"].href, bounds)
        to_scene = Transformer.from_crs("EPSG:4326", grid.crs, always_xy=True)
        inside = geometry_mask(
            [reproject(to_scene, aoi)],
            out_shape=st.shape,
            transform=grid.transform,
            invert=True,
        )
        stats = surface_temperature(st, qa, inside)
        if stats is None:
            continue
        median, p10, p90, n = stats
        acquired = item.datetime.date()
        return WaterTemperature(
            celsius=median,
            celsius_p10=p10,
            celsius_p90=p90,
            pixels=n,
            scene_id=item.id,
            platform=str(item.properties.get("platform", "landsat")),
            acquired=acquired,
            days_from_scene=(acquired - around).days,
        )
    return None


def land_use_around(geometry: dict[str, Any], lon: float, lat: float) -> LandUse | None:
    """WorldCover shares in a 1 km ring around the water body (the polygon itself excluded)."""
    from app.services.surface_water import _local_metric

    to_metric = _local_metric(lon, lat)
    to_lonlat = Transformer.from_crs(to_metric.target_crs, "EPSG:4326", always_xy=True)
    water_m = reproject(to_metric, shape(geometry))
    ring = reproject(to_lonlat, water_m.buffer(RING_M).difference(water_m))
    client = Client.open(get_settings().pc_stac_url)
    items = sorted(
        client.search(collections=[WORLDCOVER], intersects=ring.__geo_interface__).items(),
        key=lambda it: str(it.properties.get("esa_worldcover:product_version", "")),
        reverse=True,  # v200 (2021) before v100 (2020)
    )
    if not items:
        return None
    signed = planetary_computer.sign(items[0])
    classes, grid = _read_window(signed.assets["map"].href, geometry_bounds(ring.__geo_interface__))
    inside = geometry_mask([ring], out_shape=classes.shape, transform=grid.transform, invert=True)
    return land_use_shares(classes, inside)


# Landsat scenes reach the archive within about a day; two days of margin after the window.
THERMAL_WINDOW_DAYS = 16
ARCHIVE_LAG_DAYS = 2


def thermal_window_closed(reference: date, today: date) -> bool:
    """True once no Landsat scene can still arrive for the ±16-day window around ``reference``."""
    return today > reference + timedelta(days=THERMAL_WINDOW_DAYS + ARCHIVE_LAG_DAYS)


def gather(
    geometry: dict[str, Any], lon: float, lat: float, reference: date, today: date | None = None
) -> Drivers:
    """The drivers for one assessment, fetched concurrently; each source fails independently."""
    today = today or date.today()
    drivers = Drivers(reference_date=reference)
    with ThreadPoolExecutor(max_workers=3) as pool:
        rain_job = pool.submit(rainfall_before, lon, lat, reference)
        temp_job = pool.submit(
            water_temperature_near, geometry, reference, max_days=THERMAL_WINDOW_DAYS
        )
        land_job = pool.submit(land_use_around, geometry, lon, lat)
        try:
            drivers.rainfall = rain_job.result()
            if drivers.rainfall.days_with_data == 0:
                drivers.unavailable["rainfall"] = (
                    "NASA POWER has no data for these days yet (~4-day lag)"
                )
        except Exception as exc:  # network or upstream format
            LOGGER.warning("rainfall driver unavailable: %s", exc)
            drivers.unavailable["rainfall"] = "rainfall service unreachable"
            drivers.outages.add("rainfall")
        try:
            drivers.water_temperature = temp_job.result()
            if drivers.water_temperature is None:
                drivers.unavailable["temperature"] = (
                    "no clear Landsat thermal view of enough open water within 16 days"
                )
                if thermal_window_closed(reference, today):
                    drivers.settled.add("temperature")
        except Exception as exc:
            LOGGER.warning("temperature driver unavailable: %s", exc)
            drivers.unavailable["temperature"] = "Landsat thermal data unreachable"
            drivers.outages.add("temperature")
        try:
            drivers.land_use = land_job.result()
            if drivers.land_use is None:
                drivers.unavailable["land_use"] = "no WorldCover land pixels around this water body"
                drivers.settled.add("land_use")  # WorldCover 2021 does not change
        except Exception as exc:
            LOGGER.warning("land-use driver unavailable: %s", exc)
            drivers.unavailable["land_use"] = "ESA WorldCover unreachable"
            drivers.outages.add("land_use")
    drivers.notes = interpret(drivers.rainfall, drivers.water_temperature, drivers.land_use)
    return drivers
