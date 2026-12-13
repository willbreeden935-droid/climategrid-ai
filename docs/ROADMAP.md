# Roadmap (prioritized backlog, updated for v0.3)

Done in v0.3 (was items 1, 3 and 7 of the v0.2 roadmap): user-configurable optimizer in the browser, NREL ATB costs, 7 weather years including Uri, full-year and all-weather-year checks, extreme-weather simulator, VPP economics, investment-risk screen, model-based avoided emissions, reproducibility tests and CI.

| # | Item | Why | Effort | Needs from Will |
|---|---|---|---|---|
| 1 | **Multi-year planning**: solve on representative days drawn from all 7 weather years at once (or with a reliability constraint across years) | Validation shows plans tuned to one year run short in others (10 of 24 cases) | M | none |
| 2 | Effective load-carrying capability (ELCC) for solar, wind, storage in the reserve constraint | Current reserve rule flatters high-renewable plans | M | none |
| 3 | ERCOT zonal model (4-8 zones) with transmission expansion | Transmission is a requested option; single node misses congestion | L | none (public ERCOT zonal load) |
| 4 | Hourly demand model and quantile-delta climate method (heat-wave shape, humidity); more CMIP6 models and full decades | Monthly delta method misses changes in extremes | L | none |
| 5 | Scheduled data refresh (GitHub Actions cron: PUDL nightly, GHCN daily) with change alerts on the Data sources page | Automates the "data watch" | M | optional free EIA key |
| 6 | Deploy the FastAPI service (`api/`) for long runs and programmatic access | Instructions ask for API endpoints; site already works without it | S | approve a host (free tier possible; see DEPLOYMENT.md) |
| 7 | Uncertainty: Monte Carlo over costs, gas price, growth, climate model | Show ranges, not single answers | M | none |
| 8 | Tax credits (as amended in 2025) as an optional cost case | Real project economics | S | none |
| 9 | Long-duration storage, geothermal, demand-side technology detail (heat pumps, EV charging shapes) | Wider option set | M | none |
| 10 | Second region (PJM or a European zone) | Prove the method scales | L | none |
| 11 | Optional AI explainer behind a server-side key | Plain-English Q&A on the public site | S | approve a paid API key (not required) |
| 12 | 10-15 customer discovery interviews | Test segments and pricing | M | Will's time |
