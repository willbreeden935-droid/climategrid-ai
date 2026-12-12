# ClimateGrid AI

How can electricity systems adapt to a changing climate without building more expensive, carbon-intensive infrastructure than they need?

ClimateGrid AI is a working prototype that (1) learns how weather drives electricity demand from real hourly grid data, (2) projects that demand under NASA CMIP6 climate scenarios, (3) optimizes a power system with the HiGHS solver to meet it at least cost, and (4) reports cost, lifecycle carbon and reliability for four planning strategies. The detailed case study is the Texas (ERCOT) grid; a global screening layer covers 200+ countries.

**Website:** https://willbreeden935-droid.github.io/climategrid-ai/ (installable as an app from Chrome or Edge: install icon in the address bar; on iPhone: Share → Add to Home Screen).

## What is in this folder
| Path | What |
|---|---|
| `site/` | The website: `index.html`, `data.json` (all model outputs), `img/` (images drawn from project data) |
| `pipeline/` | Python pipeline that produces `data.json` |
| `METHODOLOGY.md`, `VALIDATION_REPORT.md`, `DATA_SOURCES.md`, `COMPETITIVE_ANALYSIS.md`, `ROADMAP.md`, `MASTER_PROJECT_MEMO.md` | Project documentation |

## Install and run the pipeline
Python 3.11+.
```
pip install pandas pyarrow numpy scipy highspy scikit-learn lightgbm xarray h5netcdf h5py fsspec tzdata shapely pycountry matplotlib
npm pack world-atlas@2.0.2 && tar xzf world-atlas-2.0.2.tgz -C ~/npm   # country outlines
```
Downloads (into `~/data`): PUDL nightly parquet files `core_eia930__hourly_operations`, `core_eia930__hourly_net_generation_by_energy_source`, `out_eia__yearly_generators` (s3.us-west-2.amazonaws.com/pudl.catalyst.coop/nightly/); NOAA GHCN-Daily by-station CSVs for USW00012960, USW00003927, USW00012921, USW00013904 plus 2025-26 parquet by-year files; PyPSA technology-data `outputs/costs_{2025,2030,2040,2050}.csv`; OWID `owid-energy-data.csv`. Exact URLs are in DATA_SOURCES.md.

Run order:
1. `build_weather_load.py` – ERCOT daily load/peak + 4-station temperature
2. `demand_model.py` – three demand models, validation, SHAP
3. `cf_profiles.py` – hourly solar/wind capacity factors (EIA-930 ÷ EIA-860)
4. `fetch_cmip6.py` then `climate_demand.py` – NEX-GDDP deltas and climate-adjusted demand (download ~14 GB, ~1 h)
5. `global_layer.py`, `global_warming.py`, `world_shapes.py` – world map layer
6. `run_scenarios.py` – 72 LP runs + stress tests + Pareto (~10 min)
7. `make_images.py`, `build_site_data.py` – images and `site/data.json`

## Deploy
The site is a static folder (`site/`), deployed to GitHub Pages by `.github/workflows/pages.yml` on every push to `main`. It also runs on any static host (Netlify, Vercel, Cloudflare Pages). It is a Progressive Web App (manifest + service worker), so it installs as an app today and can be wrapped later with Capacitor (iOS/Android) or Tauri/Electron (desktop) without changes.

### Install as an app
Chrome/Edge on Mac, Windows, Linux, Android: open the site and press **Install app** on the overview page (or the install icon in the address bar). Safari on iPhone/iPad: Share → Add to Home Screen. Safari on Mac: File → Add to Dock.
