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
