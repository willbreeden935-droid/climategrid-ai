# ClimateGrid AI — working notes for Claude

Electricity-infrastructure intelligence prototype (Duke MEM master's project). Live site: https://willbreeden935-droid.github.io/climategrid-ai/ (GitHub Pages from main). Work on `dev`; Will approves merges to main.

## Seven-pillar framework (evaluate every feature against it)
1. Underutilized information: combine EIA-930 hourly load, NOAA station weather, NASA NEX-GDDP CMIP6, EIA-860 fleet, PyPSA/DEA costs, IPCC LCA.
2. Corporate demand: utilities/ISOs plan on historical weather; we test what climate-adjusted planning changes.
3. Artificial intelligence: LightGBM demand model + TreeSHAP; LP optimization; LLM only explains numbers it is given.
4. Product: web app (artifact), plain-language, desktop-installable.
5. Autonomous intelligence: data-watch table with triggers; scheduled pipeline refresh is on the roadmap.
6. Competitive advantage: avoided-infrastructure + demand-side + lifecycle carbon in one explainable view (not claimed to be unprecedented).
7. Financial and environmental value: capex, annual cost, lifecycle and embodied CO2, unserved energy.

## Rules
- Never fabricate data, costs, forecasts or validation results; label assumptions (see docs/MODEL_CARD.md).
- Distinguish observed data / model outputs / scenarios.
- Avoided vs deferred infrastructure are different; compare plans at equal reliability rules.

## Layout
- pipeline/: Python steps 1-6 (see README.md for run order). Raw data downloads go to ~/data (not committed).
- site/: index.html + app.js + opt-core.js/opt-worker.js (HiGHS WASM in vendor/) + data.json + opt.json. d3 from jsDelivr with SRI.
- The optimizer exists twice (site/opt-core.js and pipeline/opt_core.py); change both and keep tests/test_reproducibility.py green.
- Colors: Okabe-Ito only, always with a text label and a pattern or dash (Will is colorblind). Label data as observed/estimated/forecast/assumption/synthetic.
- No paid services, no keys in site/.
