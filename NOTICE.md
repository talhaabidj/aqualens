# NOTICE

AquaLens — Autonomous Freshwater Monitoring Agent
Copyright (c) 2026 Talha Abid

This repository is licensed under the MIT License
(see [LICENSE](LICENSE)). Documentation, diagrams, and other written
assets in `docs/` are covered by the same license unless explicitly
stated otherwise.

Commercial use is allowed under MIT, provided the required copyright
and license notice are retained. No separate commercial license is needed.

The MIT License does not grant trademark rights. For explicit rights to use
the "AquaLens" name or branding in a product or campaign, contact
talhaabidj1@gmail.com.

---

## Third-party software

AquaLens depends on the following third-party software. Each is used
under its own license, listed below. Full license texts can be retrieved
from the upstream projects.

### Backend (Python)

| Package | License |
| --- | --- |
| FastAPI | MIT |
| Starlette | BSD-3-Clause |
| Uvicorn | BSD-3-Clause |
| Pydantic | MIT |
| Pydantic Settings | MIT |
| SQLModel | MIT |
| SQLAlchemy | MIT |
| Alembic | MIT |
| GeoAlchemy2 | MIT |
| psycopg | LGPL-3.0 |
| NumPy | BSD-3-Clause |
| rasterio | BSD-3-Clause |
| Shapely | BSD-3-Clause |
| pyproj | MIT |
| pystac-client | Apache-2.0 |
| planetary-computer | MIT |
| google-genai | Apache-2.0 |
| Jinja2 | BSD-3-Clause |
| WeasyPrint | BSD-3-Clause |
| matplotlib | Matplotlib License (PSF-based) |
| httpx | BSD-3-Clause |
| python-multipart | Apache-2.0 |
| cryptography | Apache-2.0 OR BSD-3-Clause |
| http-ece | MIT |
| pytest | MIT |
| pytest-asyncio | Apache-2.0 |
| pytest-mock | MIT |
| respx | BSD-3-Clause |
| ruff | MIT |
| black | MIT |

### Frontend (Node)

| Package | License |
| --- | --- |
| Next.js | MIT |
| React, React DOM | MIT |
| TypeScript | Apache-2.0 |
| Tailwind CSS | MIT |
| shadcn/ui primitives (Radix UI) | MIT |
| MapLibre GL JS | BSD-3-Clause |
| Turf.js (`@turf/area`, `@turf/bbox`) | MIT |
| TanStack Query | MIT |
| Zustand | MIT |
| nuqs | MIT |
| React Hook Form | MIT |
| Zod | MIT |
| Recharts | MIT |
| Framer Motion | MIT |
| next-themes | MIT |
| sonner | MIT |
| cmdk | MIT |
| lucide-react | ISC |
| class-variance-authority | Apache-2.0 |
| clsx, tailwind-merge, vaul | MIT |
| Geist Sans / Geist Mono | OFL-1.1 |
| Instrument Serif | OFL-1.1 |
| KaTeX | MIT |
| Vitest | MIT |
| Playwright | Apache-2.0 |
| ESLint, Prettier, Stylelint | MIT |

### Data sources

| Source | Terms |
| --- | --- |
| Copernicus Sentinel-2 L2A imagery | Contains modified Copernicus Sentinel data 2016–2026, free, full and open data policy ([Sentinel data legal notice](https://sentinels.copernicus.eu/documents/247904/690755/Sentinel_Data_Legal_Notice)). The reference scenes in `backend/truth/golden/` are clipped from these scenes. |
| JRC Global Surface Water v1.3 | Copernicus programme, free of charge without restriction. Pekel, J.-F., Cottam, A., Gorelick, N., Belward, A. S. (2016) *Nature* 540, 418–422. Used for tap-to-snap lake outlines. |
| Landsat 8/9 Collection 2 Level-2 | Courtesy of the U.S. Geological Survey; public domain. Used for water surface temperature. |
| ESA WorldCover 2021 v200 | © ESA WorldCover project 2021 / Contains modified Copernicus Sentinel data (2021) processed by ESA WorldCover consortium, CC BY 4.0. Used for land use around the water. |
| NOAA GLERL / CIGLR western Lake Erie monitoring | NOAA Great Lakes Environmental Research Laboratory and the Cooperative Institute for Great Lakes Research, archived at NCEI ([doi:10.25921/11da-3x54](https://doi.org/10.25921/11da-3x54)); U.S. Government data. Used for the lab check on /verified. |
| NASA POWER | Data obtained from the NASA Langley Research Center (LaRC) POWER Project funded through the NASA Earth Science/Applied Science Program. Used for daily rainfall. |
| GLORIA | Lehmann, M. K., Gurlin, D., Pahlevan, N. et al. (2023). GLORIA – A globally representative hyperspectral in situ dataset for optical sensing of water quality. *Scientific Data* 10, 100. Data: PANGAEA, [doi:10.1594/PANGAEA.948492](https://doi.org/10.1594/PANGAEA.948492), CC BY 4.0. `backend/truth/gloria/samples.csv` is a selection (lakes and rivers since June 2016, lab chlorophyll-a, Lake Erie left out) with its columns renamed; the match-up cuts pair it with Sentinel-2 pixels. |
| Microsoft Planetary Computer | Distribution of the above (except NASA POWER, GLORIA and the NOAA samples) under the [Planetary Computer Terms of Use](https://planetarycomputer.microsoft.com/terms) and each dataset's licence. |
| Sentinel-2 cloudless 2016 by EOX IT Services GmbH | CC BY 4.0 (contains modified Copernicus Sentinel data 2016). Satellite base map. |
| OpenFreeMap base tiles | © OpenStreetMap contributors, ODbL 1.0; OpenMapTiles schema. |
| Nominatim geocoding | © OpenStreetMap contributors, [usage policy](https://operations.osmfoundation.org/policies/nominatim/). |
| caniuse-lite (build-time browser data, via Next.js) | Data from caniuse.com by Alexis Deveria, CC BY 4.0. |

### Optional Science Gate examples

The examples use [pvlib](https://github.com/pvlib/pvlib-python) (BSD-3-Clause)
and [PyEt](https://github.com/pyet-org/pyet) (MIT). Install them separately to
run the respective example. The kit bundles neither library.

### Licence inventory

Every pipeline that changes dependencies runs a licence gate (`ci/licence_gate.py`) over all
installed Python and production npm packages and requires an OSI-approved licence for each; the
report is the `licence-gate` job's `reports/licences.md`. Reviewed exceptions, with their evidence,
are in `ci/licence-exceptions.toml`.

If you ship AquaLens or a derivative, retain this NOTICE file and the
upstream attributions it references.
