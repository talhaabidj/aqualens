"""Index values that may be unknown (science 1.2.0: an index with no measurable pixel is NaN)."""

from __future__ import annotations

import math

NOT_MEASURABLE = "not measurable"


def finite_or_none(value: float | None) -> float | None:
    """``value`` for storage and JSON: None (null) instead of NaN or infinity."""
    return value if value is not None and math.isfinite(value) else None


def as_float(value: float | None) -> float:
    """A stored value for arithmetic: NaN for unknown (the hazard counts NaN as no signal)."""
    return float("nan") if value is None else float(value)


def fmt(value: float | None, digits: int = 3) -> str:
    """A value for prose: fixed decimals, or "not measurable"."""
    v = finite_or_none(value)
    return NOT_MEASURABLE if v is None else f"{v:.{digits}f}"
