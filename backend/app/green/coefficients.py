"""Coefficients for the per-assessment footprint, each with its source and an uncertainty range.

Every value is a distribution, not a point: the receipt is a Monte Carlo estimate (median and 90 %
interval). Ranges are deliberately wide where the source gives no spread; tighten them only with a
better source.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Uniform:
    low: float
    high: float
    source: str


@dataclass(frozen=True, slots=True)
class LogNormal:
    median: float
    p5: float
    p95: float
    source: str


# --- Compute (the API container) ---------------------------------------------------------------
# Cloud Carbon Footprint (CCF) methodology, GCP averages per vCPU derived from SPECpower:
# min 0.71 W (idle), max 4.26 W (100 % utilisation). Busy CPU-seconds draw ~max, the allocated
# vCPU draws ~min for the rest of the wall time.
CPU_IDLE_W = Uniform(0.60, 0.80, "Cloud Carbon Footprint, GCP min 0.71 W/vCPU")
CPU_BUSY_W = Uniform(3.50, 4.50, "Cloud Carbon Footprint, GCP max 4.26 W/vCPU")
# CCF memory coefficient 0.000392 kWh per GB-hour = 0.392 W per GB.
MEMORY_W_PER_GB = Uniform(0.31, 0.47, "Cloud Carbon Footprint, 0.392 W/GB (±20 %)")
# Google data-centre fleet PUE 2024: 1.09.
PUE = Uniform(1.08, 1.11, "Google 2025 Environmental Report, fleet PUE 1.09")
# Embodied emissions per vCPU-hour: a ~1,200 kgCO2e server over 4 years shared by ~48 vCPUs
# ≈ 0.7 g/vCPU-h (Boavizta / CCF-style time- and resource-share).
EMBODIED_G_PER_VCPU_HOUR = Uniform(0.4, 1.0, "Boavizta/CCF time-and-resource share, ~0.7 g/vCPU-h")

# Location-based grid intensity, Google Cloud region carbon data 2025 (Electricity Maps), g/kWh.
GRID_G_PER_KWH: dict[str, float] = {
    "europe-west9": 16.0,
    "us-west1": 98.0,
    "us-east1": 579.0,
}
GRID_SOURCE = "Google Cloud region carbon data 2025, location-based (Electricity Maps)"
GRID_SPREAD = 0.15  # ±15 % year-on-year and hourly variation, uniform

# --- Gemini (provider side) --------------------------------------------------------------------
# Google, "Measuring the environmental impact of delivering AI at Google scale" (arXiv 2508.15734,
# 2025): the median Gemini Apps text prompt uses 0.24 Wh (full serving stack incl. idle machines and
# PUE) and 0.26 mL water. AquaLens's agent prompts carry more context than a median chat prompt, so
# the range is widened upwards; token counts are reported alongside so readers can rescale.
LLM_WH_PER_CALL = LogNormal(
    0.24, 0.06, 1.0, "Google 2025 (arXiv 2508.15734), 0.24 Wh median prompt"
)
LLM_ML_PER_CALL = LogNormal(
    0.26, 0.10, 1.0, "Google 2025 (arXiv 2508.15734), 0.26 mL median prompt"
)
# Location-based intensity of the (undisclosed) serving data centre: from Google's implied
# market-based 125 g/kWh (0.03 g / 0.24 Wh) up to ~450 g/kWh for a fossil-heavier grid.
LLM_GRID_G_PER_KWH = Uniform(125.0, 450.0, "implied by Google 2025 (0.03 g/0.24 Wh) to 450 g/kWh")

# --- The CI runner that hosts a Duo flow session (GitLab hosted saas-linux-small-amd64) ----------
# Eco CI measured a median 3.13 W on this runner type across one main pipeline's jobs (19 October
# 2026, pipeline 2962840099; 2.7–3.6 W per job), and an embodied share of about 1.45e-4 g/s.
RUNNER_W = Uniform(2.5, 4.0, "Eco CI on GitLab saas-linux-small-amd64, median 3.13 W (2.7-3.6 W)")
RUNNER_EMBODIED_G_PER_S = Uniform(1.0e-4, 1.8e-4, "Eco CI embodied share, ~1.45e-4 g/s")
RUNNER_GRID_G_PER_KWH = 579.0  # GitLab hosted runners, GCP us-east1 (Google Cloud 2025)

# --- Data-centre water for the API itself ------------------------------------------------------
# On-site water usage effectiveness of hyperscale data centres (The Green Grid WUE metric). No
# per-region figure is published for the deployment region, so a wide typical range is used.
WUE_L_PER_KWH = Uniform(0.5, 1.8, "typical hyperscale WUE range (The Green Grid metric)")

# --- Data transfer from the imagery provider ---------------------------------------------------
# Sustainable Web Design Model v4 (sustainablewebdesign.org, "Estimating digital emissions"): energy
# per GB transferred, data centres 0.055 + networks 0.059 kWh/GB operational and 0.012 + 0.013 kWh/GB
# embodied; the user-device segment does not apply (the API is the consumer). Halved and doubled to
# span the literature. The grid is SWDM's global 494 g/kWh (Ember): the provider's region and the
# route are not known. Bytes are what the API decodes from the provider's files, an upper bound of
# the compressed transfer, plus one header read per file.
TRANSFER_KWH_PER_GB = Uniform(
    0.057, 0.228, "SWDM v4, data centre 0.055 + network 0.059 kWh/GB (x0.5-2)"
)
TRANSFER_EMBODIED_KWH_PER_GB = Uniform(
    0.0125, 0.05, "SWDM v4 embodied, 0.012 + 0.013 kWh/GB (x0.5-2)"
)
TRANSFER_GRID_G_PER_KWH = Uniform(420.0, 570.0, "SWDM v4 global grid 494 g/kWh (Ember), +-15 %")
COG_HEADER_BYTES = 16_384  # GDAL reads this much of a cloud-optimised GeoTIFF before the AOI blocks
METHOD_VERSION = "1.1.0"
METHOD = "ISO/IEC 21031:2024 SCI, GSF SCI for AI (consumer); Monte Carlo 10,000 draws"
