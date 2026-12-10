# NDVI drought score, governed by the Science Gate

A small drought score from satellite vegetation, in a different domain from AquaLens, to show the
[Science Gate kit](../../kit) is not specific to water. It is laid out as its own repository so it
can be split out unchanged (`git subtree split --prefix adopters/ndvi-drought`).

**The score.** Vegetation Condition Index per pixel, VCI = 100 · (NDVI − NDVI_min) /
(NDVI_max − NDVI_min) against the pixel's multi-year extremes (Kogan 1995). The area's class comes
from its median VCI: below 10 extreme, 10–20 severe, 20–30 moderate, 30–40 mild, otherwise none.
Pixels with no historical range are excluded and counted. Code: [`drought/vci.py`](drought/vci.py).

**Governance, one include** ([`.gitlab-ci.yml`](.gitlab-ci.yml)):

- 7 golden cases in [`truth/cases`](truth/cases), from a wet year to extreme drought, plus an area
  where some pixels have no history. Their outputs, approved once, are in
  [`truth/expectations.json`](truth/expectations.json) (tolerance 0.5 VCI, 0.02 drought share).
- 3 invariants ([`drought/invariants.py`](drought/invariants.py)): the median VCI lies in [0, 100];
  +0.05 NDVI everywhere never raises the drought class; NDVI at its multi-year maximum is never
  drought.
- The [Science] owners in [`.gitlab/CODEOWNERS`](.gitlab/CODEOWNERS) sign off any change that
  moves an approved value.

**Tried locally:** the cases pass against their baseline (exit 0). Lowering the drought threshold
from VCI 40 to 35, a science change, exits 4 ("approved values moved") and would wait for an
owner's sign-off.

```bash
PYTHONPATH=../../kit python -m science_gate_kit check    # 0 pass · 1 broken · 4 moved
python -m pytest -q                                      # the scorer's own unit tests
```

Golden inputs are synthetic (64 pixels per area around a target VCI, seed 20261015), stated in each
case file. Reference: Kogan, F. N. (1995). Application of vegetation index and brightness
temperature for drought detection. *Advances in Space Research* 15(11), 91–100. MIT licence.
