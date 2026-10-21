# Spectral indices

AquaLens computes six normalised band-math indices over the water mask
of a Sentinel-2 L2A scene. The formulas follow the standard
remote-sensing definitions; for each index the implementation lives in
[`backend/app/services/indices.py`](../backend/app/services/indices.py).

## Bands used

| Friendly name | Sentinel-2 band | Wavelength |
| --- | --- | --- |
| Blue | B02 | ~492 nm |
| Green | B03 | ~559 nm |
| Red | B04 | ~665 nm |
| Red Edge | B05 | ~704 nm |
| NIR | B08 | ~833 nm |
| SWIR | B11 | ~1610 nm |

All bands are read as surface-reflectance values scaled to `[0, 1]`
(Sentinel-2 L2A divides by 10 000). Bands with different native
resolutions are nearest-neighbour resampled to the 10 m grid before
math.

## Indices

### NDWI — Normalised Difference Water Index

```
NDWI = (Green - NIR) / (Green + NIR)        McFeeters (1996)
```

Water reflects more green than near infrared, so positive values indicate open water. Until
October 2026 AquaLens used `(NIR − SWIR) / (NIR + SWIR)`, Gao's (1996) index of *vegetation*
water content; over clear water both bands sit near 0.007, its sign was noise, and the water test
kept as little as 4.7 % of the water Sentinel-2's scene classification sees (issue #4). The water
test is `NDWI > 0 and MNDWI > 0`.

### MNDWI — Modified NDWI

```
MNDWI = (Green - SWIR) / (Green + SWIR)
```

Replaces NIR with green to reduce confusion between water and built-up
surfaces. Useful in urban catchments.

### NDTI — Normalised Difference Turbidity Index

```
NDTI = (Red - Green) / (Red + Green)
```

Higher values indicate increased turbidity (more red reflectance from
suspended sediment).

### NDCI — Normalised Difference Chlorophyll Index

```
NDCI = (RedEdge - Red) / (RedEdge + Red)
```

A proxy for chlorophyll-a using the red-edge band. Elevated values are
a precursor for harmful algal blooms but not a direct toxin measurement.

### NDVI — Normalised Difference Vegetation Index

```
NDVI = (NIR - Red) / (NIR + Red)
```

Targets vegetation but is included to flag floating biomass and
shoreline stress that often co-occur with water-quality issues.

### WRI — Water Ratio Index

```
WRI = (Green + Red) / (NIR + SWIR)
```

Values ≥ 1 indicate moisture; values above 2.5 typically indicate clear
open water.

## Aggregation

Each index is aggregated to the **median** over the scored water pixels:

1. Apply the AOI polygon; remove no-data and SCL cloud, cloud shadow and thin cirrus.
2. Align the 20 m bands (B05, B11, SCL) to the 10 m grid by their geolocation.
3. Keep pixels that pass the water test (`NDWI > 0` and `MNDWI > 0`) and do not touch land.
4. For each index, leave out pixels where one of its bands reads at or below zero (science 1.2.0).
   Very dark water can fall below the BOA offset and is clipped to 0, which makes the ratio exactly
   +1 or −1 whatever the water holds. The water test in step 3 still uses those pixels.
5. Compute `median`, `min`, `max`, `stddev`, and `sample_count` (the pixels the index used).

The aggregate plus an interpretation string (`"high turbidity"` etc.)
is what lands in the `spectral_indices` table.

## Citations

- McFeeters, S. K. (1996). The use of the Normalized Difference Water Index (NDWI) in the
  delineation of open water features. *Int. J. Remote Sensing* 17(7), 1425–1432.
- Xu, H. (2006). Modification of normalised difference water index (NDWI) to enhance open water
  features in remotely sensed imagery. *Int. J. Remote Sensing* 27(14), 3025–3033.
- Mishra, S., Mishra, D. R. (2012). Normalized difference chlorophyll index. *Remote Sensing of
  Environment* 117, 394–406.
- *Types of water indices and their applications* — Innoter, used for NDTI and WRI definitions.
- *Sentinel-2 NDCI* — Lens by Upstream Tech.
- *NDVI* — NASA Earthdata.
