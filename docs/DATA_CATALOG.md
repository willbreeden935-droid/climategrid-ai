# Data catalog

Label key used on the website: **Observed** (measured), **Estimated** (model output), **Forecast/Projection** (future), **Assumption** (chosen value), **Synthetic** (made up; none is used in any result).

| Dataset | Label | Source and access | Coverage used | Licence / terms | Where used |
|---|---|---|---|---|---|
| EIA-930 hourly demand and net generation by fuel (ERCOT) | Observed | Catalyst Cooperative PUDL nightly parquet, `s3.us-west-2.amazonaws.com/pudl.catalyst.coop/nightly/` (core_eia930__hourly_operations, core_eia930__hourly_net_generation_by_energy_source) | Jul 2015 - Dec 2026 | US government public domain; PUDL CC-BY-4.0 | Demand model, load shapes, solar/wind capacity factors, historical carbon |
| EIA-860 generators (capacity, dates, retirements, storage MWh) | Observed | PUDL `out_eia__yearly_generators` | 2025 release | Public domain / CC-BY-4.0 | Existing fleet by target year |
| EIA-923 unit heat rates | Observed | Same PUDL table (`unit_heat_rate_mmbtu_per_mwh`), 2024, capacity-weighted | ERCOT CC 7.33, gas steam 12.04, coal 10.95 MMBtu/MWh | Public domain | Existing-fleet fuel cost and emissions |
| Fuel cost (ERCOT delivered gas, coal) | Observed | EIA-923 via PUDL (`fuel_cost_per_mmbtu`), 2025 | Gas $3.15, coal $1.93/MMBtu (default, user-adjustable) | Public domain | Optimizer default |
| NOAA GHCN-Daily, 4 stations (DFW USW00003927, San Antonio USW00012921, Houston IAH USW00012960, Austin USW00013904) | Observed | `noaa-ghcn-pds.s3.amazonaws.com` (by_station CSV + by_year parquet) | 2015 - 2026 | NOAA open data | Demand model |
| NASA NEX-GDDP-CMIP6 daily tas (ACCESS-CM2, MIROC6, MPI-ESM1-2-HR) | Projection | `nex-gddp-cmip6.s3.us-west-2.amazonaws.com` | 6 sample years 2005-2014 and 2045-2054, SSP2-4.5 and SSP5-8.5 | NASA open data | Climate deltas |
| NREL ATB 2024 v3 (electricity) | Projection | `oedi-data-lake.s3.amazonaws.com/ATB/electricity/csv/2024/v3.0.0/ATBe.csv` | Market case, 30-yr cost recovery; UtilityPV Class 5, Land-based wind Class 4, NG CT F-frame, NG 2-on-1 CC H-frame, Nuclear Large, utility battery 2-10 h; 2025-2050; Conservative/Moderate/Advanced | CC-BY-4.0 | New-build costs (inflated 2022$ to 2024$ with CPI-U, factor 1.072) |
| IPCC AR5 WGIII Annex III lifecycle medians | Observed (literature) | Published report | Solar 48, wind 11, nuclear 12 g/kWh; gas upstream derived | Citation | Lifecycle carbon |
| EPA 40 CFR 98 Table C-1 combustion factors | Observed (literature) | eCFR | Gas 53.06 kg/MMBtu, coal 97.2 (lignite/sub-bituminous mix, assumption) | Public domain | Direct emissions |
| Battery embodied carbon | Observed (literature) | Kallitsis et al. 2024, J. Cleaner Production 449 | 60-120 kg/kWh, midpoint 90 | Citation | Lifecycle carbon |
| Winter Storm Uri unconstrained demand, 10-20 Feb 2021 | **Estimated** | This project's demand model replaces curtailed observed load (peak 81.3 GW est. vs 69.2 GW observed) | 11 days | n/a | Weather year 2021 |
| Representative days | Estimated (derived) | k-means (12 clusters) on daily load/solar/wind + forced extreme days | 15-17 days per weather year | n/a | Fast optimizer |
| Our World in Data energy (Ember, Energy Institute) | Observed | raw.githubusercontent.com/owid/energy-data | Latest year per country | CC-BY-4.0 | World map |
| NWS 7-day forecast | Forecast | api.weather.gov, fetched by the user's browser | Live | Public domain | Climate scenarios page |
| Defaults: reserve margin 15%, VOLL $10,000/MWh, VPP limits, 95%/92% availability, 0.7%/°C thermal derate, 0.4%/°C PV loss, 0.5%/yr degradation, 85% battery round-trip | **Assumption** | Documented in MODEL_CARD.md | | | Optimizer, simulator |

Not used and why: EIA API, Grid Status, ERA5, Cambium, eGRID/AVERT, NASA POWER, NOAA CDO. The build environment cannot reach those hosts and the same underlying EIA/NOAA data is available through the public mirrors above. AVERT/eGRID historical marginal factors are intentionally **not** extrapolated; avoided emissions come from the optimizer for each future year.


## v0.4: nationwide coverage (13 EIA-930 regions + Lower 48)

Pipeline: `pipeline/nation/` (regions.py → build_hourly.py → demand.py → fetch_cmip6.py → climate.py → history.py → build_inputs.py), then `pipeline/validate_optimizer.py` and `pipeline/make_reference.py`. Output: `site/regions/<REGION>.json` and `site/regions/index.json`.

- **Regions**: EIA's own region code for each balancing authority (PUDL `core_eia__codes_balancing_authorities`). SIKE→MIDW, WAUE→CENT, GRID→NW assigned by hand (no code in PUDL). Alaska and Hawaii are not in EIA-930 and are not covered. **Lower 48** = sum of the 13 regions on one copper plate (no transmission limits between regions) — labelled on the site.
- **Load** [Observed]: sum of BA `demand_adjusted_mwh`. BA hours more than 50% off the BA's one-week median are interpolated (zeros and day-long dropouts EIA's adjustment missed); region hours >40% off the 25-hour median likewise.
- **Solar/wind capacity factors**: EIA-930 generation / EIA-860 capacity in operation that month. A region-year is accepted if its annual CF is 0.14-0.34 (solar) or 0.18-0.50 (wind); otherwise the hourly shape is kept and the level rescaled to the region's accepted years [Estimated]. Regions with no accepted year or <1 GW installed borrow a neighbour's profile [Estimated]: NY and NE solar from MIDA; CAR wind from MIDA; SE, TEN, FLA wind from MIDW ×0.7 (assumption: weaker resource). Lower 48 = capacity-weighted mean of the cleaned regional CFs.
- **Hydro** [Observed]: EIA-930 conventional hydro; the optimizer may reshape it within each day's observed energy, up to EIA-860 hydro capacity. **Other** (geothermal, biomass, other) [Observed]: fixed profile; its emissions are not counted (assumption).
- **Imports** [Assumption]: capped at the 99th percentile of observed hourly net imports 2019-2025 (EIA-930 interchange), priced at $60/MWh and 0.37 t CO₂/MWh by default (user-adjustable). Exports not modelled.
- **Fleet**: EIA-860 per region, as before; oil CTs/engines counted with gas peakers and oil steam with gas steam (assumption); pumped storage counted as storage with 10 h (assumption, EIA-860 gives no energy).
- **Heat rates, fuel prices** [Observed]: EIA-923 2025, generation-weighted heat rates and fuel-weighted delivered prices per region (US average where a region has none). Peaker heat rate 10.5 remains an assumption.
- **Weather**: 2-5 NOAA GHCN-Daily airports per region (49 in total, listed in `pipeline/nation/regions.py`); Lower 48 = load-weighted mean of regions.
- **Demand models**: same three models as Texas, trained 2019-2023, tested 2024-2025. Piecewise temperature terms are kept only where ≥20 training days lie past the knot (prevents free extrapolation). Uri adjustment applies to Texas only; other regions' February 2021 load is as observed (SPP and MISO also shed some load).
- **Climate**: CMIP6 deltas at each region's station cells; Lower 48 = load-weighted mean.
- **Costs**: NREL ATB 2024 national (no regional multipliers).

| Code | Region | Peak GW (3-h, 2025) | TWh 2025 | Import cap GW | Gas $/MMBtu | Peak error, calendar model | Peak error, gradient boosting | Solar profile | Wind profile |
|---|---|---|---|---|---|---|---|---|---|
| CAL | California | 53.7 | 272.9 | 11.5 | 4.43 | 5.6% | 3.2% | observed | observed |
| CAR | Carolinas | 46.2 | 230.2 | 2.2 | 5.18 | 10.7% | 3.4% | observed | borrowed from MIDA x0.7 (assumption: weaker resource) |
| CENT | Central | 54.4 | 299.7 | 1.3 | 3.1 | 7.5% | 3.3% | observed shape; level estimated in 2021, 2022, 2023 | observed |
| FLA | Florida | 54.4 | 267.8 | 2.3 | 4.83 | 8.0% | 3.3% | observed | borrowed from MIDW x0.7 (assumption: weaker resource) |
| MIDA | Mid-Atlantic | 158.8 | 843.2 | 0.5 | 3.61 | 7.1% | 2.6% | observed shape; level estimated in 2019, 2020, 2021, 2022, 2023 | observed |
| MIDW | Midwest | 131.6 | 724.9 | 9.4 | 3.7 | 6.4% | 2.4% | observed shape; level estimated in 2019, 2020, 2021, 2022, 2023 | observed |
| NE | New England | 25.6 | 115.3 | 3.9 | 6.24 | 6.8% | 2.5% | borrowed from MIDA | observed |
| NY | New York | 31.4 | 151.6 | 5.1 | 4.37 | 6.1% | 2.2% | borrowed from MIDA | observed |
| NW | Northwest | 63.6 | 373.2 | 2.1 | 3.16 | 4.8% | 2.3% | observed | observed |
| SE | Southeast | 46.1 | 241.4 | 1.3 | 4.2 | 9.3% | 4.0% | observed | borrowed from MIDW x0.7 (assumption: weaker resource) |
| SW | Southwest | 26.9 | 122.5 | 1.9 | 2.64 | 7.1% | 4.0% | observed | observed |
| TEN | Tennessee | 34.7 | 170.7 | 3.5 | 3.83 | 10.1% | 3.4% | observed | borrowed from MIDW x0.7 (assumption: weaker resource) |
| TEX | Texas | 83.4 | 488.0 | 0.9 | 3.16 | 8.1% | 3.2% | observed | observed |
| US48 | Lower 48 (all 13 regions) | 758.8 | 4301.3 | 10.2 | 3.91 | 4.8% | 1.7% | capacity-weighted mean of the 13 regions (cleaned) | capacity-weighted mean of the 13 regions (cleaned) |

Optimizer validation, all regions: 28 cases, mean |cost gap| representative days vs full year 1.58%, max 5.62%, 6 plans short in at least one other weather year.
