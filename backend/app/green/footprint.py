"""Per-assessment footprint receipt: energy, carbon (SCI) and water, with a 90 % interval.

SCI = (E × I + M) / R with R = one water assessment (ISO/IEC 21031:2024). E has three parts:
the API's own compute (measured CPU and wall time), the data pulled from the imagery provider
(bytes decoded from its files, charged with the Sustainable Web Design Model v4 per-GB energy and
embodied figures) and the Gemini calls the assessment made (GSF SCI for AI, consumer view:
provider energy per call from Google's 2025 measurements).
Uncertainty is propagated by Monte Carlo over every coefficient's range (10,000 draws,
vectorised; ~2 ms). Draws are seeded per assessment, so a receipt is reproducible.

Time complexity O(D) for D draws; no I/O.
"""

from __future__ import annotations

import hashlib
from dataclasses import asdict, dataclass, field

import numpy as np

from app.green import coefficients as c

DRAWS = 10_000


@dataclass(frozen=True, slots=True)
class LlmUsage:
    model: str
    calls: int
    tokens_in: int | None
    tokens_out: int | None


# The API's Cloud Run memory (deploy/gcp/deploy.sh --memory); tests/test_memory.py keeps them equal.
API_MEMORY_GB = 2.0


@dataclass(frozen=True, slots=True)
class Measurement:
    cpu_seconds: float
    wall_seconds: float
    memory_gb: float = API_MEMORY_GB
    llm: tuple[LlmUsage, ...] = ()
    provider_bytes: int = 0
    """Bytes decoded from the imagery provider's files for this assessment; 0 from the cut cache."""


@dataclass(frozen=True, slots=True)
class Interval:
    median: float
    p5: float
    p95: float


@dataclass(slots=True)
class Receipt:
    energy_wh: Interval
    co2e_g: Interval
    water_ml: Interval
    compute_co2e_g: float  # medians of each part, for the "where it comes from" breakdown
    llm_co2e_g: float
    embodied_co2e_g: float
    transfer_co2e_g: float  # the imagery bytes: operational and embodied, median
    provider_bytes: int
    llm_calls: int
    llm_tokens: int | None
    cpu_seconds: float
    wall_seconds: float
    region: str
    grid_g_per_kwh: float
    method: str = c.METHOD
    method_version: str = c.METHOD_VERSION
    sources: list[str] = field(default_factory=list)

    def as_dict(self) -> dict:
        return asdict(self)


def _uniform(rng: np.random.Generator, u: c.Uniform) -> np.ndarray:
    return rng.uniform(u.low, u.high, DRAWS)


def _lognormal(rng: np.random.Generator, d: c.LogNormal) -> np.ndarray:
    # Asymmetric 90 % interval: fit sigma to the wider side so the interval is never narrower
    # than the source allows.
    z = 1.6448536269514722
    sigma = max(np.log(d.p95 / d.median), np.log(d.median / d.p5)) / z
    return rng.lognormal(np.log(d.median), sigma, DRAWS)


def _interval(x: np.ndarray) -> Interval:
    p5, p50, p95 = np.percentile(x, [5, 50, 95])
    return Interval(median=float(p50), p5=float(p5), p95=float(p95))


def estimate(m: Measurement, region: str, seed_key: str) -> Receipt:
    """Monte Carlo receipt for one assessment. ``seed_key`` makes it reproducible."""
    if region not in c.GRID_G_PER_KWH:
        raise ValueError(f"unknown region {region!r}; known: {sorted(c.GRID_G_PER_KWH)}")
    seed = int.from_bytes(hashlib.sha256(seed_key.encode()).digest()[:8], "big")
    rng = np.random.default_rng(seed)

    busy_s = min(m.cpu_seconds, m.wall_seconds) if m.wall_seconds else m.cpu_seconds
    idle_s = max(m.wall_seconds - busy_s, 0.0)
    pue = _uniform(rng, c.PUE)
    compute_wh = (
        (
            busy_s * _uniform(rng, c.CPU_BUSY_W)
            + idle_s * _uniform(rng, c.CPU_IDLE_W)
            + m.wall_seconds * m.memory_gb * _uniform(rng, c.MEMORY_W_PER_GB)
        )
        / 3600.0
        * pue
    )
    grid = c.GRID_G_PER_KWH[region] * rng.uniform(1 - c.GRID_SPREAD, 1 + c.GRID_SPREAD, DRAWS)
    compute_g = compute_wh / 1000.0 * grid
    embodied_g = (m.wall_seconds / 3600.0) * _uniform(rng, c.EMBODIED_G_PER_VCPU_HOUR)

    gb = m.provider_bytes / 1e9
    transfer_grid = _uniform(rng, c.TRANSFER_GRID_G_PER_KWH)
    transfer_wh = gb * _uniform(rng, c.TRANSFER_KWH_PER_GB) * 1000.0
    transfer_g = (
        transfer_wh / 1000.0 + gb * _uniform(rng, c.TRANSFER_EMBODIED_KWH_PER_GB)
    ) * transfer_grid

    calls = sum(u.calls for u in m.llm)
    llm_wh = _lognormal(rng, c.LLM_WH_PER_CALL) * calls
    llm_g = llm_wh / 1000.0 * _uniform(rng, c.LLM_GRID_G_PER_KWH)
    llm_ml = _lognormal(rng, c.LLM_ML_PER_CALL) * calls
    compute_ml = compute_wh / 1000.0 * _uniform(rng, c.WUE_L_PER_KWH) * 1000.0

    tokens = [
        (u.tokens_in or 0) + (u.tokens_out or 0)
        for u in m.llm
        if u.tokens_in is not None and u.tokens_out is not None
    ]
    return Receipt(
        energy_wh=_interval(compute_wh + transfer_wh + llm_wh),
        co2e_g=_interval(compute_g + transfer_g + llm_g + embodied_g),
        water_ml=_interval(compute_ml + llm_ml),
        compute_co2e_g=float(np.median(compute_g)),
        llm_co2e_g=float(np.median(llm_g)),
        embodied_co2e_g=float(np.median(embodied_g)),
        transfer_co2e_g=float(np.median(transfer_g)),
        provider_bytes=int(m.provider_bytes),
        llm_calls=calls,
        llm_tokens=sum(tokens) if len(tokens) == len(m.llm) else None,
        cpu_seconds=round(m.cpu_seconds, 3),
        wall_seconds=round(m.wall_seconds, 3),
        region=region,
        grid_g_per_kwh=c.GRID_G_PER_KWH[region],
        sources=sorted(
            {
                c.CPU_BUSY_W.source,
                c.MEMORY_W_PER_GB.source,
                c.PUE.source,
                c.EMBODIED_G_PER_VCPU_HOUR.source,
                c.GRID_SOURCE,
                c.LLM_WH_PER_CALL.source,
                c.LLM_GRID_G_PER_KWH.source,
                c.WUE_L_PER_KWH.source,
                c.TRANSFER_KWH_PER_GB.source,
                c.TRANSFER_EMBODIED_KWH_PER_GB.source,
            }
        ),
    )
