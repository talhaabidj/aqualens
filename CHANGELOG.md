# Changelog

## v1.1.0 (science version 1.1.0)

- **Science:** subtract the Sentinel-2 BOA reflectance offset (−1000 DN) for processing baselines 04.00 and later. Public scores move at 12 of 14 reference sites; three sites change level from medium to low (Lake Erie central 2025, Lake Atitlán, Lake Titicaca Puno Bay). Earth Truth: 17 known invariant failures before, 0 after. Past assessments are restated on the next production deploy. See issue #1, !42 and !46.
- Other changes: sampling planner and drinking-water sources, NOAA lab-truth checks, `/verified` page, STAC and CSV exports, watch alerts, operator key and rate limits, per-assessment footprint receipt, Cloud Run deployment pipeline, science sign-off tooling.
- Full notes: `release-notes/v1.1.0.md`.

## v1.0.0

- May 2026 release (science version 1.0.0).
