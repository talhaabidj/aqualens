# Data provider contract

AquaLens reads Sentinel-2 L2A from Microsoft Planetary Computer. Its science depends on a few facts
about those files that the provider can change without notice. In May 2026 one such change (ESA's
processing baseline 04.00 offset, from 2022) made every score since 2022 wrong while every test was
green (issue #1). The science now handles it. The data provider contract makes sure the next
change is caught the day it happens, whether or not it affects AquaLens.

## What is checked, every day

Upstream Watch (`backend/app/science/upstream_watch.py`) reads the newest clear scene of each
watched lake. On that same scene it checks these clauses (`backend/app/science/provider_contract.py`):

| Clause | Kind | What must hold |
|---|---|---|
| `baseline_matches_metadata` | break | The catalogue's `s2:processing_baseline` equals `PROCESSING_BASELINE` in ESA's product metadata (`MTD_MSIL2A.xml`). AquaLens picks the offset from the catalogue value. |
| `offset_matches_baseline` | break | Every `BOA_ADD_OFFSET` in that metadata equals the offset AquaLens applies for the baseline: −1000 DN from 04.00, none before. |
| `nodata_declared` | break | Each band file read (B04, B08, SCL) declares no-data = 0 in its GeoTIFF header (tag 42113), read from the raw header bytes. Tools that trust the header count empty pixels as data when it is missing. |
| `nodata_pixels_unscored` | break | No empty pixel (DN 0) reached AquaLens's scoring. AquaLens masks DN 0 itself, so this holds whatever the header says. If it fails, AquaLens results are affected. |
| `one_copy_per_acquisition` | information | One catalogue item per acquisition. Planetary Computer also holds reprocessed copies of some 2019 and 2021 acquisitions, with a different baseline and offset; AquaLens applies the offset of the copy it read. |
| `scale_offset_published` | information | The STAC item publishes `raster:bands` scale and offset, so generic tools can convert DN. Planetary Computer does not ([microsoft/PlanetaryComputer#134](https://github.com/microsoft/PlanetaryComputer/issues/134), open since November 2022). |

Nothing here feeds a score, a level or an alert. The clauses are verification only.

## What happens when a clause breaks

1. The watch writes the clauses into `report.json` (`provider`) and `provider-issue.md`.
2. It files one issue labelled `provider-contract` for each set of failing clauses, with the
   evidence, whether AquaLens's results are affected, and a facts-only draft report for the provider.
   The same set of failing clauses is never filed twice.
3. It asks Upstream Analyst (advisory: one note, no changes) to check that each statement in the
   draft is backed by the evidence and that AquaLens is (or is not) affected.
4. A person decides whether to report it to the provider and records the decision under `provider`
   in `backend/truth/watch_decisions.json` by merge request (reason, link, who, date). The watch then
   lists the break as known instead of filing again.
5. `/verified` shows the clauses under "Data provider: Planetary Computer", with the issue link.

The science health of the watch (`healthy`) does not change when a provider clause breaks. A provider
change that does affect AquaLens shows as `affects_aqualens: true` and is a science issue.
