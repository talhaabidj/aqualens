# Changelog

## v1.1.0 (science version 1.1.0)

- **Science:** the 2022 Sentinel-2 offset is corrected, cloud is never scored, bands are aligned by geolocation, and the water test uses the standard green/near-infrared NDWI. The risk level follows the WHO chlorophyll alert levels: against 213 NOAA lab samples the level matches the lab's band 58 % of the time (33 % before) and catches all 3 toxic samples. Confidence is reported beside every score, and too little clear water gives no score. Earth Truth: 20 reference scenes, 87 checks, 0 failures. Past assessments are restated on deploy.
- **Product:** the confidence card; 12 months from space; land use around the water; a GEMS/Water export for SDG 6.3.2 Level 2; organisation API keys; the sampling planner and drinking-water sources; NOAA lab truth; `/verified`; STAC and CSV exports; watch alerts; footprint receipts.
- **Platform:** seven GitLab Duo flows, the Science Reviewer agent, Duo Code Review, an MCP server, OpenTelemetry, the Science Gate kit and a second adopter, a daily Upstream Watch, and CI that fails only when something is broken.
- **Security:** 35 known dependency vulnerabilities fixed; pip-audit in CI; operator key and rate limits.
- Full notes: `release-notes/v1.1.0.md`.

## v1.0.0

- May 2026 release (science version 1.0.0).
