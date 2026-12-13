# Model card: ClimateGrid AI v0.3

## 1. Demand model (daily energy and daily peak, ERCOT)
- **Type:** ensemble of ridge regression with piecewise temperature terms (B) and LightGBM gradient boosting on the detrended target (C). Calendar-only ridge (A) is the baseline.
- **Inputs:** 4-station mean daily temperature (mean, max, min, previous day), heating/cooling degree days, weekday, US federal holidays, season, linear growth trend.
- **Training:** Jul 2015 - Dec 2023, excluding Winter Storm Uri (10-20 Feb 2021). **Test:** 2024-01-01 to 2026-12-05, never used in training.
- **Performance (peak, level-adjusted MAPE):** A 7.9%, B 3.5%, C 3.3%; coldest 5% of days: A 15.0%, C 3.1%. Raw test bias about -5% (growth under-forecast).
- **Intended use:** temperature sensitivity of demand and its change under warming. **Not for:** day-ahead operations, growth forecasting.
- **Climate sensitivity used by the optimizer:** for every day of 2019-2025, demand ratio at +1 °C and +3 °C from the ensemble; fitted to ratio(ΔT) = 1 + aΔT + bΔT². Checked against the full model for 2025 weather under SSP2-4.5 in 2050: mean absolute difference 0.28% of daily demand (3.05% vs 3.11% average increase).

## 2. Climate projection
- NASA NEX-GDDP-CMIP6, 3 models (ACCESS-CM2, MIROC6, MPI-ESM1-2-HR), SSP2-4.5 and SSP5-8.5; monthly mean warming of 6 sampled years 2045-2054 vs 2005-2014 at the 4 station cells; scaled linearly as (year - 2020)/40.
- Limitations: temperature only; mean shift by month (no change in heat-wave shape or humidity); 3 models and 6 years mean scenarios overlap noisily at mid-century.

## 3. Capacity-expansion and dispatch optimizer
- **Type:** linear program, minimizes yearly cost = annualized new capacity + efficiency + fuel and variable O&M + value of lost load (+ optional carbon price). Solved with HiGHS (WebAssembly in the browser, scipy in Python).
- **Time:** 3-hour steps. Fast mode: 15-17 representative days per weather year (12 k-means clusters + highest demand, highest net demand, lowest-wind high-demand, hottest, coldest days), weighted to 365 days, storage cyclic per day. Full mode: 2,920 chronological steps.
- **Existing fleet:** EIA-860, retirements as announced plus fossil units older than 60 years. Existing gas/coal efficiency from EIA-923.
- **New options:** solar, onshore wind, gas combined cycle, gas peaker, nuclear (from 2035), batteries (1-8 h, 85% round trip), virtual power plants, efficiency, pausable large loads.
- **Constraints:** energy balance each step; availability 95% thermal, 92% nuclear, minus user outages and temperature derates; VPP limited by size, hours per day, response rate, and daily energy neutrality with rebound; planning reserve on the 12 (fast) or 60 (full) tightest steps by demand and by net demand.
- **Key assumptions (user adjustable):** discount rate 7% real, reserve margin 15%, VOLL $10,000/MWh, gas $3.15/MMBtu, ATB Moderate costs, VPP $45/kW-yr, 10% of peak, 4 h/day, 10% rebound, 85% response; efficiency up to 15% of temperature-driven load at $50/MWh.
- **Validation:** see TEST_RESULTS.md. Representative-day cost within 1.6% of the full-year answer on average (max 6.4%, 24 cases). Browser and Python implementations agree to better than 0.001%.
- **Known weaknesses:** single node (no transmission); reserve credits solar and wind at their output in the tightest steps instead of ELCC; storage cannot shift energy between representative days; no unit commitment, ramping or minimum generation; costs before tax credits; plans optimized on one weather year often run short in others (10 of 24 validation cases).
- **Intended use:** education, screening, comparing strategies under transparent assumptions. **Not for:** investment decisions, resource adequacy compliance, price forecasting.

## 4. Investment-risk screen
Spreadsheet-style cash flow: ATB capex and O&M, observed ERCOT capacity factors, user price, 0.5%/yr degradation, climate output loss (solar 0.4%/°C, gas 0.7%/°C, applied to summer share), optional carbon price from 2035. No taxes, credits, financing structure, curtailment or price-shape risk.

## 5. Explanations
"Why this answer" is a fixed template filled with solved numbers. No AI service runs on the public site, and no text is generated beyond the template.

## 6. Ethical and use considerations
Results can be mistaken for predictions; every page labels data types and says scenarios are not forecasts. Winter Storm Uri demand is an estimate and is labeled. No personal data is collected; uploaded files never leave the browser.
