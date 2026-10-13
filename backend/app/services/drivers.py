"""Physical drivers around a satellite assessment: recent rainfall and water temperature.

These are independent lines of evidence with a physical reason to matter. They explain and
qualify an assessment; they never change its score (the hazard comes from the water's optics).

* **Rainfall** in the 7 days before the scene, from NASA POWER daily point data
  (``PRECTOTCORR``, bias-corrected MERRA-2/GEOS precipitation; public domain, no key; ~4-day
  latency). Heavy rain washes soil and nutrients into lakes and raises turbidity for days.
* **Water surface temperature** from the Landsat 8/9 Collection 2 Level-2 scene closest in time
  (``lwir11``, Kelvin = DN x 0.00341802 + 149.0), over pixels Landsat's own QA flags as clear
  water, eroded 2 pixels (60 m) from the shore because the thermal band is natively 100 m.
  Cyanobacteria out-compete other algae in warm water (above ~25 degC; Paerl & Huisman 2008).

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
from shapely import ops
from shapely.geometry import shape

from app.core.config import get_settings
from app.science.fetch import _read_window, geometry_bounds
from app.services.surface_water import erode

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
class Note:
    driver: str  # rainfall | temperature
    level: str  # info | watch
    text: str


@dataclass(slots=True)
class Drivers:
    reference_date: date
    rainfall: Rainfall | None = None
    water_temperature: WaterTemperature | None = None
    notes: list[Note] = field(default_factory=list)
    unavailable: dict[str, str] = field(default_factory=dict)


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


def interpret(rain: Rainfall | None, temp: WaterTemperature | None) -> list[Note]:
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
            [ops.transform(to_scene.transform, aoi)],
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


def gather(geometry: dict[str, Any], lon: float, lat: float, reference: date) -> Drivers:
    """Both drivers for one assessment, fetched concurrently; each source fails independently."""
    drivers = Drivers(reference_date=reference)
    with ThreadPoolExecutor(max_workers=2) as pool:
        rain_job = pool.submit(rainfall_before, lon, lat, reference)
        temp_job = pool.submit(water_temperature_near, geometry, reference)
        try:
            drivers.rainfall = rain_job.result()
            if drivers.rainfall.days_with_data == 0:
                drivers.unavailable["rainfall"] = (
                    "NASA POWER has no data for these days yet (~4-day lag)"
                )
        except Exception as exc:  # network or upstream format
            LOGGER.warning("rainfall driver unavailable: %s", exc)
            drivers.unavailable["rainfall"] = "rainfall service unreachable"
        try:
            drivers.water_temperature = temp_job.result()
            if drivers.water_temperature is None:
                drivers.unavailable["temperature"] = (
                    "no clear Landsat thermal view of enough open water within 16 days"
                )
        except Exception as exc:
            LOGGER.warning("temperature driver unavailable: %s", exc)
            drivers.unavailable["temperature"] = "Landsat thermal data unreachable"
    drivers.notes = interpret(drivers.rainfall, drivers.water_temperature)
    return drivers
