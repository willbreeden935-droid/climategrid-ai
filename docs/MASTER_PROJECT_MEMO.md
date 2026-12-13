# ClimateGrid AI — one-page master's project memo

**Question.** How can electricity systems adapt to a changing climate without building more expensive, carbon-intensive infrastructure than they need?

**What was built.** A working platform that links ten years of real hourly Texas grid data, NOAA weather, NASA CMIP6 projections, EIA plant data and published cost and lifecycle-carbon data to (1) a machine-learning demand model, (2) a HiGHS capacity-expansion optimizer and (3) a plain-language website with an AI explainer, installable as a desktop app.

**Evidence so far (ERCOT case study).**
- Weather-aware AI cuts daily peak forecast error from 7.9% to 3.3% (weather-only skill, unseen 2024–26 days). Growth surprises still dominate raw error (~5%).
- NASA models imply about +1.5 °C Texas summer warming by 2050 (SSP2-4.5), adding ~2.6% to annual peak and ~3% to energy: real but smaller than economic growth.
- With equal reliability rules, adding efficiency and flexible demand avoids ~6 GW of new gas and ~$6B of capital by 2050 and saves ~$0.5B a year.
- Pricing lifecycle carbon cuts emissions ~72% for ~27% higher annual cost; embodied carbon of new solar and batteries becomes material.
- All plans optimized on a single weather year fail in a 2023-like heat year; flexible and clean-heavy plans fail more. Planning must use multiple extreme weather years.

**Contribution.** Not the first to combine climate and grid planning; the contribution is an explainable, accessible integration of avoided/deferred infrastructure, demand-side options and lifecycle carbon, with transparent validation.

**Next.** Multi-year optimization, hourly heat-wave modeling, US cost data, a second region, and customer discovery with utilities and regulators.
