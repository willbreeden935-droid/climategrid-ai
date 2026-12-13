# Data sources (registry)

| Source | Use | Access | Coverage / freshness | License / notes | Limitations |
|---|---|---|---|---|---|
| EIA-930 hourly balancing-authority demand & generation by source, via Catalyst Cooperative PUDL nightly (`core_eia930__hourly_operations`, `..._net_generation_by_energy_source`) | ERCOT hourly load, generation mix, CFs | https://s3.us-west-2.amazonaws.com/pudl.catalyst.coop/nightly/ | Jul 2015 – Dec 2026; updated nightly | US public domain (EIA); PUDL CC-BY-4.0 | Self-reported by BAs; "adjusted" values used; fuel categories changed mid-2024 (combined) |
| EIA-860 generators via PUDL (`out_eia__yearly_generators`) | Existing fleet, retirements, battery MW/MWh, monthly solar/wind capacity | same | Report year 2025 | Public domain | Planned retirements are announcements only |
| NOAA GHCN-Daily (stations IAH, DFW, SAT, AUS) | Daily Tmax/Tmin | https://noaa-ghcn-pds.s3.amazonaws.com (by_station CSV to Feb 2025; parquet by_year for 2025-26) | 2015 – Dec 2026 | Public domain | Four airports, equal weights (not population-weighted) |
| NASA NEX-GDDP-CMIP6 v2.0 | Daily tas for ACCESS-CM2, MIROC6, MPI-ESM1-2-HR, historical + SSP2-4.5/SSP5-8.5 | https://nex-gddp-cmip6.s3.us-west-2.amazonaws.com | 0.25°, 6 sampled years per period (2005-14, 2045-54) | CC-BY-SA 4.0 | 3 models only; sampled years leave interannual noise |
| PyPSA technology-data (Danish Energy Agency, Lazard, Form Energy, etc.) | Capex, FOM, VOM, lifetime, efficiency | https://raw.githubusercontent.com/PyPSA/technology-data/master/outputs/ | Cost years 2025, 2030, 2040, 2050 (EUR 2025) | GPL-3.0 repo; underlying sources cited per row | European catalogue; converted at 1.10 USD/EUR |
| EIA-923 fuel costs via PUDL | Gas $3.15/MMBtu, coal $1.93/MMBtu (ERCOT 2025 weighted) | PUDL | 2025 | Public domain | Single-year price |
| IPCC AR5 WGIII Annex III (2014) | Lifecycle gCO2e/kWh medians: coal 820, gas CC 490, utility PV 48, wind 11, nuclear 12 | Published | 2014 | — | Older PV data; UNECE (2021) gives lower PV values |
| Kallitsis et al. 2024, J. Cleaner Production 449 | Li-ion cradle-to-gate 60–120 kgCO2e/kWh (90 used) | Published | 2024 | — | Varies by production location |
| Brattle Group 2023, "Real Reliability: The Value of Virtual Power" | VPP net cost ≈ 40–60% of alternatives (40% of gas peaker used) | https://www.brattle.com/real-reliability/ | 2023 | — | Prototypical utility, not ERCOT |
| LBNL 2018 cost of saved energy | 2.5¢/kWh program-admin cost (doubled to 5¢ for total cost, assumption) | https://emp.lbl.gov/news/cost-saving-electricity-remains-low | 2009–2015 programs | — | National average |
| US EPA 2023 social cost of greenhouse gases | $190/tCO2 (2020 emissions, 2% discount) for strategy 4 | EPA report | 2023 | — | Policy-sensitive |
| Our World in Data energy dataset (Ember, Energy Institute) | Global demand, growth, carbon intensity | https://raw.githubusercontent.com/owid/energy-data/master/owid-energy-data.csv | to 2025 | CC-BY-4.0 | Country level only |
| world-atlas 2.0.2 (Natural Earth 110m) | Country outlines | npm | — | ISC / public domain | Simplified |

Not yet integrated (investigated in the prompt, on roadmap): ERA5/Copernicus CDS, NASA POWER, Sup3rCC, Cambium, NREL ATB (US costs), ENTSO-E, Global Solar/Wind Atlas, utility IRPs and PUC filings, building-stock data. Several hosts were not reachable from the build environment.
