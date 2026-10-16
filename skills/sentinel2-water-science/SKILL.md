---
name: sentinel2-water-science
description: Facts about Sentinel-2 L2A data and the AquaLens water science (bands, offsets, SCL, NDWI, NDCI, WHO levels, confidence) for diagnosing and fixing science issues. Use when reasoning about reflectance, masks, band alignment, indices or risk levels.
metadata:
  slash-command: enabled
---

# Sentinel-2 L2A and the AquaLens water science

## Data (Microsoft Planetary Computer, collection `sentinel-2-l2a`)
- Bottom-of-atmosphere reflectance as integer DNs. From ESA processing baseline **04.00** (25 Jan
  2022): `reflectance = (DN - 1000) / 10000` (BOA_ADD_OFFSET = -1000). Earlier baselines:
  `DN / 10000`. The baseline is in the item properties (`s2:processing_baseline`).
- 10 m bands: B02 blue, B03 green, B04 red, B08 NIR. 20 m bands: B05 red edge (705 nm), B11 SWIR
  (1610 nm), and the Scene Classification Layer (SCL). 20 m bands are aligned to the 10 m grid by
  their geotransforms (`align_to_grid`), never by array position.
- SCL classes used: 6 water; 3 cloud shadow, 8 and 9 cloud, 10 thin cirrus (never scored).

## Science (production code: `backend/app/services/`)
- Water test: McFeeters NDWI = (B03 - B08) / (B03 + B08). Medians use water pixels that do not touch
  land; fewer than 50 clear water pixels is `insufficient` (no score, no alert).
- NDCI = (B05 - B04) / (B05 + B04) → chlorophyll-a (Mishra & Mishra 2012) → WHO 2021 alert levels
  for cyanobacteria (alert 1 at 12 µg/L, alert 2 at 24 µg/L). Turbidity and floating biomass can
  raise the level; weak water signal never does.
- Confidence: cloud share, glint (high SWIR over water), shoreline share, 90 % bootstrap interval.
- Sentinel-2 has no 620 nm band, so it cannot isolate cyanobacteria (phycocyanin); the chlorophyll
  estimate is experimental and reads low against NOAA lab samples (median bias about -5.4 µg/L).

## Lab truth
NOAA GLERL/CIGLR western Lake Erie samples (213 match-ups, `python -m app.science.noaa check`):
the level is in the lab's WHO band 58 % of the time; 122 of 143 alert-level samples are flagged;
20 of 70 lower samples are flagged too (false alarms). Quote these with their limits.
