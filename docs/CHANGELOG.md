# Changelog

## 0.3.0 (dev branch, 13 Dec 2026): Phase 2
- **Live optimizer**: HiGHS WebAssembly in a Web Worker with a job queue and progress display; every assumption user-configurable; fast (representative days, about 0.1 s) and full-year (about 3 s) modes; results download as JSON.
- Strategy comparison and cost-vs-carbon curve computed live (previously 72 precomputed runs).
- New inputs: NREL ATB 2024 costs (3 scenarios); 7 observed weather years 2019-2025; Uri demand estimated; EIA-923 existing-fleet heat rates; per-day climate sensitivity for any year 2026-2060.
- New pages: Extreme weather simulator, Virtual power plant economics, Infrastructure investment risk, Avoided emissions (model-based), Research validation, Data sources; 10-page navigation (old links redirect).
- Live 7-day NWS forecast with a rough peak estimate.
- Accessibility: Okabe-Ito palette, patterns, dashes, direct labels, data-type badges, skip link.
- Python reference model, validation of representative days, FastAPI service (not deployed), pytest + ruff + Node + Playwright tests in CI.
- Security: subresource integrity for d3; `.env.example`; no keys anywhere.
- Docs: AUDIT, ROADMAP, COMPETITIVE_ANALYSIS, DATA_CATALOG, MODEL_CARD, API_SETUP, RESEARCH_METHODOLOGY, CHANGELOG, TEST_RESULTS, DEPLOYMENT.

## 0.2.0 (12 Dec 2026)
Standalone public website on GitHub Pages, installable PWA, cinematic design, new thermometer logo.

## 0.1.0 (12 Dec 2026)
First release: demand models, CMIP6 climate effect, 72 precomputed optimizer runs, world map, carbon payback, data workspace.
