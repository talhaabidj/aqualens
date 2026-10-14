# Changelog

## v1.1.0 (science version 1.1.0)

- **Science:** three governed fixes. (1) Subtract the Sentinel-2 BOA reflectance offset (−1000 DN) for processing baselines 04.00 and later. (2) Never score SCL cloud, cloud shadow or thin cirrus as water, and refuse a scene with no clear view. (3) Align the 20 m bands to the 10 m grid by geolocation. Three reference lakes move from medium to low; Earth Truth goes from 17 known violations to 0 across 51 checks. Past assessments are restated on deploy. See #1, #3, #5.
- Other changes: sampling planner and drinking-water sources, NOAA lab truth, `/verified`, STAC and CSV exports, watch alerts, operator key and rate limits, per-assessment footprint receipt, Cloud Run deployment pipeline, science sign-off tooling, a daily Upstream Watch, and CI that fails only when something is broken.
- Full notes: `release-notes/v1.1.0.md`.

## v1.0.0

- May 2026 release (science version 1.0.0).
