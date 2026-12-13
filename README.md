# ClimateGrid AI

How can electricity systems adapt to a changing climate without building more expensive, carbon-intensive infrastructure than they need?

ClimateGrid AI is a working prototype that (1) learns how weather drives electricity demand from real hourly grid data, (2) projects that demand under NASA CMIP6 climate scenarios, (3) optimizes a power system with the HiGHS solver to meet it at least cost, and (4) reports cost, lifecycle carbon and reliability. Since v0.3 every optimization runs live in the browser with your own assumptions. Since v0.4 it covers every grid region of the contiguous US (the 13 EIA-930 regions) and the Lower 48 as a whole; pick a region from the menu or the map. A global screening layer covers 200+ countries. Data pipeline: `pipeline/nation/` (see docs/DATA_CATALOG.md). The older Texas-only scripts in `pipeline/` are kept for reference.

**Website:** https://willbreeden935-droid.github.io/climategrid-ai/ (installable as an app from Chrome or Edge: install icon in the address bar; on iPhone: Share → Add to Home Screen).

## What is in this folder
| Path | What |
|---|---|
| `site/` | The website: `index.html`, `app.js`, `opt-core.js` (the optimizer model), `opt-worker.js` (runs it in a Web Worker), `vendor/highs.*` (HiGHS solver, WebAssembly, MIT licence), `data.json` (demand, climate, world data), `opt.json` (optimizer inputs), `validation.json` |
| `pipeline/` | Python pipeline that builds the JSON files; `opt_core.py` is the Python reference version of the optimizer |
| `api/` | Optional FastAPI server (same model), not deployed |
| `tests/` | pytest, Node and Playwright tests |
| `docs/` | AUDIT, ROADMAP, COMPETITIVE_ANALYSIS, DATA_CATALOG, MODEL_CARD, API_SETUP, RESEARCH_METHODOLOGY, CHANGELOG, TEST_RESULTS, DEPLOYMENT, screenshots, and the v0.2 documents |

## Status (v0.3, dev branch)
| Feature | Status |
|---|---|
| Live, user-configurable capacity optimizer (browser) | Functional |
| Strategy comparison, cost-vs-carbon curve | Functional |
| Extreme-weather / compound stress simulator | Functional (observed events + user stress; not a stochastic weather generator) |
| VPP economics | Functional |
| Infrastructure investment risk | Partial (screening cash flow; prices are user assumptions) |
| Avoided emissions (model-based, by year) | Functional |
| Demand model + climate projections | Functional (temperature only, 3 climate models) |
| Transmission | Blocked: single-node model; needs zonal network data (roadmap) |
| Automatic data refresh | Not built (roadmap) |
| FastAPI backend | Code and tests done; not deployed (needs a host, Will to approve) |
| AI explainer on the public site | Off (would need a server-side key); template explanations instead |
| Synthetic data | None used |

## Run locally
```
python -m http.server 8765 --directory site          # website at http://localhost:8765
pip install -r requirements-test.txt && python -m pytest -q
uvicorn api.main:app --reload                         # optional API at http://127.0.0.1:8000/docs
```
No keys are needed. See docs/API_SETUP.md for optional free keys.

## Rebuild the data
`pip install -r requirements.txt`. Downloads go into `~/data`; exact URLs in docs/DATA_CATALOG.md (PUDL nightly parquet, NOAA GHCN, NASA NEX-GDDP-CMIP6, NREL ATB 2024 `ATBe.csv`, PyPSA technology-data, OWID).
Run order: `build_weather_load.py`, `demand_model.py`, `cf_profiles.py`, `fetch_cmip6.py`, `climate_demand.py`, `global_layer.py`, `global_warming.py`, `world_shapes.py`, `run_scenarios.py`, `make_images.py`, `build_site_data.py`, then `build_optimizer_inputs.py`, `validate_optimizer.py`, `make_reference.py`.

## Deploy
The site is a static folder (`site/`), deployed to GitHub Pages by `.github/workflows/pages.yml` on every push to `main`. It also runs on any static host (Netlify, Vercel, Cloudflare Pages). It is a Progressive Web App (manifest + service worker), so it installs as an app today and can be wrapped later with Capacitor (iOS/Android) or Tauri/Electron (desktop) without changes.

### Install as an app
Chrome/Edge on Mac, Windows, Linux, Android: open the site and press **Install app** on the dashboard (or the install icon in the address bar). Safari on iPhone/iPad: Share → Add to Home Screen. Safari on Mac: File → Add to Dock.
