# Methodology

## 1. Climate-adjusted demand
- Target: ERCOT daily energy (MWh) and daily peak (MW), EIA-930 adjusted demand, local time.
- Weather: mean of four NOAA stations (Houston IAH, Dallas-Fort Worth, San Antonio, Austin): Tmax, Tmin, Tmean, previous-day Tmean.
- Features: piecewise-linear temperature terms (knots 0–31 °C), extreme-heat terms (Tmax > 30/33/36/39 °C), extreme-cold terms (Tmin < 0/−5 °C), HDD/CDD (18.3 °C base) and lags, weekday, US federal holidays, seasonal harmonics, linear growth trend.
- Models: A conventional (trend + month×weekend, no weather); B weather regression (ridge, log target); C LightGBM on the detrended target (trend from B).
- Training July 2015 – Dec 2023, excluding Feb 10–20 2021 (Winter Storm Uri load shed). Test Jan 2024 – Dec 2026.
- Attribution: TreeSHAP (LightGBM `pred_contrib`) grouped into five driver families. These are model associations, not causal effects.

## 2. Climate projections
- NASA NEX-GDDP-CMIP6 daily `tas` at the four station grid cells; models ACCESS-CM2, MIROC6, MPI-ESM1-2-HR; SSP2-4.5 and SSP5-8.5.
- Monthly delta = mean(2045,46,48,50,52,54) − mean(2005,06,08,10,12,14). Applied to observed 2016–2025 weather, scaled linearly to target year Y by (Y−2020)/40 (assumption: linear warming).
- Climate effect on demand = ensemble mean of models B and C (trend held fixed), because trees cannot extrapolate beyond observed temperatures. Weather-driven and socioeconomic growth are reported separately.
- At 2050 the two SSPs overlap within sampling noise; scenarios diverge mostly after mid-century.

## 3. Capacity-expansion optimization
- Linear program solved with HiGHS (scipy `linprog`), 2,920 three-hour steps of the 2025 weather year (load shape × growth × daily climate ratio; solar/wind CFs = EIA-930 generation ÷ EIA-860 capacity).
- Existing fleet from EIA-860 (coal 13.8 GW, gas CC 43 GW, peakers 14 GW, nuclear 5.1 GW, solar 33.9 GW, wind 40.7 GW, batteries 19.6 GW/33 GWh). Retire on announced date or at age > 60 for fossil units (assumption).
- New options: utility solar, onshore wind, gas CC, gas peaker, nuclear, batteries (1–8 h), energy efficiency (≤15% of temperature/time-sensitive load), flexible demand/VPP (≤10% of peak, ≤4 h/day, daily energy-neutral with 10% rebound).
- Constraints: hourly balance; 15% planning reserve on the 60 highest-load and 60 highest net-load steps with derated firm capacity (thermal 95% availability, new 4-h battery credit = energy/4, existing battery 40%); unserved energy at $10,000/MWh.
- Climate supply effects: PV −0.4%/°C, thermal −0.7%/°C of summer warming (engineering approximations).
- Objective: annualized capex (7% real) + FOM + VOM + fuel; strategy 4 adds $190/t on lifecycle emissions.
- Strategies: (1) plan on historical-weather demand, then dispatch against climate-adjusted demand; (2) climate-adjusted, supply only; (3) + efficiency and flexible demand; (4) + lifecycle carbon price.
- Stress test: each plan dispatched (no new builds, reserve rule off) against 2023 (record heat) load shape and CFs, scaled to the same level.
- Pareto: epsilon-constraint on lifecycle emissions (100% → 22% of unconstrained), strategies 2 and 3, 2035 and 2050.

## 4. Lifecycle carbon
- Operational: combustion factors (gas 0.198 tCO2/MWh_th ÷ efficiency; coal 0.336).
- Gas supply chain: IPCC NGCC 490 g/kWh minus combustion at 58% efficiency, scaled per unit of fuel.
- Embodied (one-time): solar/wind = IPCC median g/kWh × observed ERCOT CF × lifetime; batteries 90 kgCO2e/kWh. Annualized over life for the annual lifecycle metric. No double counting: renewable lifecycle values are treated as entirely embodied.
- Carbon payback (site): upfront embodied vs avoided emissions at 2025 ERCOT average lifecycle intensity, declining at a user-set rate.

## 5. Assumptions table
| Assumption | Value | Basis |
|---|---|---|
| Currency | 1.10 USD/EUR | assumption |
| Discount rate | 7% real | assumption, common in planning studies |
| Gas / coal price | $3.15 / $1.93 per MMBtu | EIA-923 ERCOT 2025 |
| VPP cost | 40% of gas peaker annualized cost | Brattle 2023 |
| Efficiency cost | $50/MWh saved | LBNL 2018 × 2 |
| Social cost of carbon | $190/t | EPA 2023 |
| Lead times (yrs) | DR 1, solar 2, battery 2, wind 3, peaker 3, CC 5, nuclear 12 | assumption |
| Fossil retirement age | 60 years | assumption |

## 6. Explainability and the LLM
The "Explain with AI" feature sends only the computed numbers to Claude with an instruction not to invent figures, causes or sources. All numerical attribution comes from SHAP or the optimizer.
