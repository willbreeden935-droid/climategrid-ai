# Deployment

## Website (live, free)
- Static folder `site/`, deployed to GitHub Pages by `.github/workflows/pages.yml` on every push to `main`.
- `dev` branch is for previews; it is tested by `.github/workflows/tests.yml` but not deployed. Merge `dev` → `main` only after Will approves.
- Progressive Web App: `manifest.webmanifest` + `sw.js` (cache `cg-v3`); installs on desktop and phones. The optimizer (HiGHS WebAssembly, `site/vendor/`) works offline once cached.
- Third-party at runtime: d3 7.9.0 from jsDelivr with a subresource-integrity hash; Google Fonts (falls back to system fonts); api.weather.gov (optional, user-triggered).

## Local development
```
python -m http.server 8765 --directory site      # open http://localhost:8765
pip install -r requirements-test.txt && python -m pytest -q && ruff check pipeline tests api
npm install --no-save playwright@1 && npx playwright install chromium && node tests/e2e_smoke.cjs
uvicorn api.main:app --reload                       # optional API at http://127.0.0.1:8000/docs
```
Rebuilding data from scratch: `pip install -r requirements.txt`, then the pipeline order in README.md, then `python pipeline/build_optimizer_inputs.py`, `python pipeline/validate_optimizer.py`, `python pipeline/make_reference.py`.

## API server (code ready, not deployed)
`api/main.py` (FastAPI): `GET /api/v1/climate/scenarios`, `GET /api/v1/demand/project`, `POST /api/v1/optimization/run`, `GET /api/v1/jobs/status/{id}`, `POST /api/v1/reliability/analyze`. In-memory job queue with a thread pool, input validation, queue limit (429). Single process; a persistent queue (Redis) would be needed for several instances.

### Infrastructure cost estimates (not incurred; prices change, check before deciding)
| Option | Expected cost | Notes |
|---|---|---|
| GitHub Pages (current site) | $0 | Public repo |
| API on a free web-service tier (e.g. Render free, which Will already uses for GridFuture) | $0 | Sleeps when idle; cold start of tens of seconds; enough for demos |
| API on a small always-on instance (about 1 vCPU, 1-2 GB RAM) | roughly $7-25/month | Typical entry tiers on Render, Fly.io, Railway |
| Scheduled data refresh in GitHub Actions | $0 for public repos | Nightly job about 10-20 minutes |
| LLM explainer | usage-based | Only if approved |
Nothing has been deployed beyond GitHub Pages and no paid resource has been created.

## Turning it into an app
Already installable (PWA). Store apps later: Capacitor (iOS/Android) or Tauri (desktop) wrapping `site/` without code changes.
