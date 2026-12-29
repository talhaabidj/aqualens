"""Atmospheric pressure in kPa for a single station, O(1)."""

from pyet import calc_press


def score(inputs: dict[str, float]) -> dict[str, float]:
    return {"pressure_kpa": float(calc_press(inputs["elevation_m"]))}


def check(inputs: dict[str, float], outputs: dict[str, float]) -> list[tuple[str, bool, float, float]]:
    pressure = outputs["pressure_kpa"]
    higher = score({"elevation_m": inputs["elevation_m"] + 100})["pressure_kpa"]
    return [
        ("positive pressure", pressure > 0, pressure, 0),
        ("pressure falls with height", higher < pressure, higher, pressure),
    ]
