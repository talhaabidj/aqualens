"""Angle of incidence in degrees for a single panel and sun position, O(1)."""

from pvlib.irradiance import aoi


def score(inputs: dict[str, float]) -> dict[str, float]:
    return {"angle_deg": float(aoi(**inputs))}


def check(inputs: dict[str, float], outputs: dict[str, float]) -> list[tuple[str, bool, float, float]]:
    rotated = inputs.copy()
    for key in ("solar_azimuth", "surface_azimuth"):
        rotated[key] = (inputs[key] + 90) % 360
    angle = outputs["angle_deg"]
    drift = abs(angle - score(rotated)["angle_deg"])
    return [
        ("physical range", 0 <= angle <= 180, angle, 180),
        ("common rotation", drift <= 1e-6, drift, 1e-6),
    ]
