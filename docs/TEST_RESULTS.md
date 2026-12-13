# Test results (13 Dec 2026, dev branch)

Run with `python -m pytest -q`, `ruff check pipeline tests api`, `node tests/e2e_smoke.cjs`. The same commands run in GitHub Actions (`.github/workflows/tests.yml`) on every push to `dev` and `main`.

## Summary
| Suite | Result |
|---|---|
| ruff (pipeline, tests, api) | All checks passed |
| pytest: data integrity (6) | 6 passed |
| pytest: model behaviour (6) | 6 passed |
| pytest: reproducibility, Python vs stored reference (5) and browser model in Node vs Python (5) | 10 passed |
| pytest: API (4) | 4 passed |
| **Total** | **26 passed, 0 failed** |
| End-to-end (Chromium, all 10 pages; runs optimizer, stress test, VPP comparison) | 0 script errors (font and weather hosts blocked in the test sandbox, as expected) |

## Browser solver vs Python solver
Same inputs, two independent implementations of the formulation (RESEARCH_METHODOLOGY.md §3), both using HiGHS.

| Case | Python objective, $B/yr | Browser (Node, HiGHS WASM) | Browser solve time |
|---|---|---|---|
| 2035 plan, moderate warming, 2025 weather | 10.568868 | 10.568868 | 60 ms |
| 2050 plan, $190/t lifecycle carbon | 42.847675 | 42.847675 | 72 ms |
| 2040 plan, 2021 weather (Uri), 10 GW data centers, 30% flexible | 17.733918 | 17.733918 | 63 ms |
| 2045 plan, high emissions, Advanced costs, no nuclear | 17.222272 | 17.222272 | 62 ms |
| Today's fleet through Uri, 30% thermal outages (485.6 GWh unserved) | 5.302356 | 5.302356 | 41 ms |

New builds agree within 0.1% or 1 MW; unserved energy within 0.5 GWh (test tolerances). The Research validation page lets anyone repeat this check in their own browser.

## Representative days vs full chronological year (24 cases, `pipeline/validate_optimizer.py`)
Grid: target year {2035, 2050} × weather year {2021, 2023, 2025} × carbon {none, $190/t lifecycle} × demand flexibility {on, off}.
- Yearly cost: mean absolute difference **1.56%**, maximum **6.42%** (2035, 2023 weather, $190/t, no flexibility). Largest gaps occur with high carbon prices, where storage timing matters more.
- New capacity: usually within 1%; largest difference 7.9%.
- **Reliability (main finding):** when each representative-day plan is run through every day of all 7 observed weather years, **10 of 24** plans have a shortfall in at least one year. Shortfalls concentrate in plans without demand flexibility and in high-carbon-price 2050 plans (up to 5 of 7 years, up to 403 GWh in 2021 weather). Plans with flexibility and no carbon price had no shortfall in any year. This is why the site offers a full-year, all-weather-years check for every plan and why multi-year planning is roadmap item 1.

## Climate sensitivity approximation
Quadratic per-day fit vs full demand model (2025 weather, SSP2-4.5, 2050): mean absolute difference 0.28% of daily demand; average effect 3.05% (fit) vs 3.11% (model).

## Demand model (unchanged from v0.2)
Peak MAPE, level adjusted, test 2024-01-01 to 2026-12-05: calendar 7.9%, weather regression 3.5%, gradient boosting 3.3%.

## Not tested / known gaps
- Accessibility audit with a screen reader and automated contrast checker (manual review only: palette is Okabe-Ito, every series has a text label and a pattern or dash).
- Mobile layout checked only by responsive CSS review, not on devices.
- NWS forecast fetch could not be exercised in the sandbox (host blocked); it fails gracefully with a message.
- Load testing of the API (not deployed).

Screenshots of every page: `docs/screenshots/`.
