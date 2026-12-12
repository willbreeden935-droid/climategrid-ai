# ClimateGrid AI — working notes for Claude

Electricity-infrastructure intelligence prototype (Duke MEM master's project). Live site: https://claude.ai/artifact/4SMYH8uKEZZGAAmJBucHwa (artifact slug 1bd5ab02-bfb7-46a7-b7f0-447815e658d5).

## Seven-pillar framework (evaluate every feature against it)
1. Underutilized information: combine EIA-930 hourly load, NOAA station weather, NASA NEX-GDDP CMIP6, EIA-860 fleet, PyPSA/DEA costs, IPCC LCA.
2. Corporate demand: utilities/ISOs plan on historical weather; we test what climate-adjusted planning changes.
3. Artificial intelligence: LightGBM demand model + TreeSHAP; LP optimization; LLM only explains numbers it is given.
4. Product: web app (artifact), plain-language, desktop-installable.
5. Autonomous intelligence: data-watch table with triggers; scheduled pipeline refresh is on the roadmap.
6. Competitive advantage: avoided-infrastructure + demand-side + lifecycle carbon in one explainable view (not claimed to be unprecedented).
7. Financial and environmental value: capex, annual cost, lifecycle and embodied CO2, unserved energy.

## Rules
- Never fabricate data, costs, forecasts or validation results; label assumptions (see METHODOLOGY.md table).
- Distinguish observed data / model outputs / scenarios.
- Avoided vs deferred infrastructure are different; compare plans at equal reliability rules.

## Layout
- pipeline/: Python steps 1-6 (see README.md for run order). Raw data downloads go to ~/data (not committed).
- site/: index.html + data.json + img/ (published with publish_files; d3 loads from jsDelivr).
