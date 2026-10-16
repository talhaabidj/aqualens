---
name: sci-footprint
description: How AquaLens measures and reports its own footprint (SCI per assessment and per pipeline, Eco CI energy, the energy alarm) and how to state a change honestly. Use when a task mentions carbon, energy, SCI, green-report, Eco CI or sustainability.
metadata:
  slash-command: enabled
---

# SCI footprint

## Method
- Software Carbon Intensity, ISO/IEC 21031:2024: `SCI = (E × I + M) / R`, with E energy (kWh), I grid
  intensity (g CO2e/kWh, location-based), M embodied emissions share, R the functional unit.
- Per assessment (R = one water-quality assessment): model calls follow the Green Software
  Foundation's SCI for AI (consumer view); each assessment stores a receipt with a 90 % interval.
- Per pipeline (R = one pipeline run): Eco CI v5.3.0 measures every job on GitLab's hosted runners;
  grid 579 g/kWh (Google Cloud us-east1, 2025); `ci/green_report.py` turns it into SCI per pipeline
  and compares each job with the last main pipeline (growth above 30 % on jobs over 20 J is a warning).

## Reporting a change
- Before and after with the same R, the same inputs and the IDs behind both (assessment ids,
  pipeline ids). Medians with the interval.
- Say what was not measured. Never net the footprint against the product's benefit (the handprint
  is reported separately).
- Current figures and evidence: `docs/green.md`.
