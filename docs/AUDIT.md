# ClimateGrid AI: audit of v0.2 (live site as of 13 Dec 2026)

Audited: https://willbreeden935-droid.github.io/climategrid-ai/ (branch `main`, commit a97b328) and the repository pipeline.
Method: read every page's code path, re-ran the pipeline scripts, checked the data each chart reads, and compared features with the
Project 3 requirements in the master development instructions.

## Status summary

| Area | v0.2 status | Notes |
|---|---|---|
| Demand model (calendar, weather regression, gradient boosting) | Functional | Out-of-sample test 2024-2026; peak MAPE 3.3% (level adjusted). Raw test bias about -5%: growth, not weather, is the main error. |
| Climate projections (NASA NEX-GDDP-CMIP6) | Functional, limited | 3 models, 2 SSPs, 6 sample years per period, temperature only (no humidity), delta method. |
| Capacity optimizer | **Simulated (precomputed)** | 72 HiGHS runs solved offline; the "Plan the grid" page only browses them. Users cannot change assumptions. This is the main gap. |
| Extreme-weather / compound-risk simulation | Partial | One stress test: each plan re-dispatched on 2023 weather. No user scenarios, no winter (Uri) case, no correlated stressors. |
| Virtual power plant (VPP) economics | Partial | Flexible demand is in the LP (10% of peak, 4 h/day, 10% rebound) but none of it is user-configurable; "Avoided costs" quick calculator is arithmetic only. |
| Infrastructure investment risk (cash flow, NPV, stranded assets) | Missing | |
| Lifecycle / avoided emissions | Functional, simplified | Carbon payback uses average grid intensity extrapolated forward at a user-chosen decline rate; the instructions ask not to extrapolate historical factors indefinitely. |
| Explainability | Functional | Fixed "why this answer" cards; AI explainer is off on the public site (needs a server-side key) and falls back to a rule-based summary. |
| Global screening map | Functional | OWID/Ember + one CMIP6 model. |
| Data upload workspace | Functional | Client-side only; nothing leaves the browser. |
| Backend / API | Missing | Static site only; no FastAPI service, no job queue. |
| Tests / CI | Missing | CI deploys Pages only. No pytest, ruff, Playwright. |
| Docs | Partial | 8 docs from v0.1; no DATA_CATALOG, MODEL_CARD, API_SETUP, TEST_RESULTS, CHANGELOG, DEPLOYMENT, `.env.example`. |

## Findings

**Data and models**
1. Technology costs came from PyPSA technology-data (Danish Energy Agency) converted from euros. The instructions name NREL ATB; US costs differ, especially for wind and nuclear. *Fixed in v0.3: NREL ATB 2024 v3, three cost scenarios.*
2. Only one weather year (2025) was used for planning. A plan that looks fine on 2025 failed in a 2023-like year (disclosed). *v0.3: 7 observed weather years (2019-2025) selectable, plus every plan can be re-run through all 7.*
3. Winter Storm Uri (Feb 2021) observed demand is lower than true demand because of rotating outages. v0.2 excluded it from training but had no winter stress case. *v0.3: Uri days are rescaled to the demand model's estimate of unconstrained demand (estimated peak 81 GW vs 69 GW observed) and flagged as estimated.*
4. Existing gas units used new-plant efficiency, understating fuel cost and emissions. *v0.3: existing fleet heat rates from EIA-923 (PUDL 2024): combined cycle 7.33, gas steam 12.0, coal 10.95 MMBtu/MWh; peakers 10.5 (assumption, not reported).*
5. The climate effect was available only for 2035 and 2050. *v0.3: per-day climate sensitivity (quadratic in warming, fitted to the demand model) lets any year 2026-2060 and any extra warming be run; checked against the full model: mean absolute difference 0.28% of daily demand.*
6. Lifecycle factors are IPCC AR5 medians (2014). Newer harmonized reviews exist; flagged in the model card.

**Optimizer formulation**
7. Planning reserve credits solar and wind at their output in the tightest periods rather than an ELCC; this is optimistic for high renewable shares. Disclosed; ELCC is on the roadmap.
8. Storage cannot shift energy between representative days (cyclic each day). Long-duration storage is therefore undervalued. Full-year chronological mode does not have this limit.
9. Single-node model: no transmission constraints inside ERCOT. Transmission is listed as an option in the instructions; it is **blocked** until zonal network data is added (ERCOT zonal load is public, but line limits need ERCOT/EIA data that the build environment cannot reach).
10. Tax credits (IRA, as amended in 2025) are not modelled. Costs are pre-credit.

**User experience and accessibility**
11. Navigation used 11 tabs that did not match the requested 10-page structure. *v0.3 restructured.*
12. Colors (teal, coral, amber, blue) were the only way to tell some series apart, which fails for colorblind users. *v0.3: Okabe-Ito palette, direct text labels on every series, dashes and patterns as a second cue.*
13. Every chart now needs units and a source line; several v0.2 charts lacked a source line.

**Security and privacy**
14. No secrets in the repository or front end (checked: `git grep -i -E "key|token|secret"` returns only documentation text). The AI explainer only uses the Claude host's `sample` capability when the page runs inside Claude; on the public site it is off.
15. Uploaded load files are processed in the browser and never sent anywhere.
16. Third-party script: d3 7.9.0 from jsDelivr without subresource integrity. *v0.3: SRI hash added.* HiGHS WebAssembly is vendored in the repo (MIT licence).

**Engineering**
17. No automated tests; no linting; no reproducibility check of results. *v0.3: pytest (data integrity, Python vs browser solver), ruff, Node test of the browser model, CI on every push.*
18. Precomputed results were not reproducible from the website. *v0.3: every result on the optimizer page is computed live from the inputs shown, and the same inputs reproduce the same numbers in Python.*
