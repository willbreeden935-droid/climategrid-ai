# Research methodology

**Question.** How can an electricity system adapt to a changing climate without building more expensive, carbon-intensive infrastructure than it needs? Case study: ERCOT (Texas), chosen because it is islanded (no imports to model) and has complete public hourly data.

## 1. Separating weather, climate and growth
- *Weather* (days): observed temperatures drive the demand model; the NWS 7-day forecast is shown separately and never used for long-term planning.
- *Climate* (decades): CMIP6 monthly warming is added to observed weather years (delta method), and the demand model's response gives the climate effect.
- *Growth*: a single user assumption (% a year from 2025), plus explicit large loads. The demand model's trend is held fixed when computing the climate effect, so the two are never mixed.
- Observed weather years are normalized to the 2025 demand level with the model's fitted trend (e.g. 2019 × 1.185).

## 2. Demand
See MODEL_CARD.md §1. Daily climate ratios are applied to the observed hourly shape of the same day (the hourly shape itself does not change with climate: a limitation).

## 3. Optimizer formulation
Index: steps t (3 h, weight w_t = days represented), days d, technologies k. Decision variables: new capacity N_k ≥ 0 (solar, wind, CCGT, OCGT, nuclear, battery power P and energy E, VPP), efficiency share EE ∈ [0, ee_max]; per step dispatch of solar, wind, existing and new CC and CT, nuclear, coal, gas steam, battery charge/discharge/state of charge, VPP down/up, paused large load, unserved energy.

Objective (US$/yr): Σ_k N_k·(capex_k·CRF(r, life_k) + FOM_k) + VPP·cost + EE·cost_mwh·Σ_t w_t·3·WS_t + Σ_t w_t·3·Σ_v (VC_v + carbon price·EF_v)·x_v,t, with unserved energy at VOLL.

Constraints:
1. Balance: Σ generation + discharge − charge + VPP down − VPP up + paused load + unserved + EE·WS_t = L_t.
2. Availability: solar ≤ (F+N)·cf_s,t·(1 − 0.004·ΔT⁺); wind ≤ (F+N)·cf_w,t; thermal ≤ (F+N)·0.95·(1 − 0.007·ΔT⁺)·(1 − outage); nuclear ≤ (F+N)·0.92·(1 − outage).
3. Storage: SOC_t = SOC_t−1 + √0.85·3·charge − 3/√0.85·discharge, cyclic within each representative day (fast) or the whole run (full); charge, discharge ≤ P; SOC ≤ E; new E between 1 and 8 × new P.
4. VPP: down ≤ response·N_VPP; up ≤ N_VPP; daily Σ up = (1 + rebound)·Σ down; daily Σ 3·down ≤ hours·N_VPP; N_VPP ≤ share·peak.
5. Paused large load: ≤ flexible share × large load; ≤ 4 h a day.
6. Reserve: on the top 12 (fast) or 60 (full) steps by demand and by net demand: firm thermal + nuclear + solar·cf + wind·cf + 0.25·E + response·VPP ≥ (1 + RM)·(L − EE·WS).

Demand: L_t = observed load × level-to-2025 × (1+g)^(Y−2025) × (1 + a_dΔT_d + b_dΔT_d²) + large load; WS_t = load above the year's 10th percentile (temperature- and time-sensitive part addressable by efficiency).

Implemented twice from this specification: `site/opt-core.js` (browser) and `pipeline/opt_core.py` (Python).

## 4. Representative days and validation
Per weather year, k-means with 12 clusters on [hourly load/mean, solar cf, wind cf] of non-extreme days; medoids are kept with cluster sizes as weights; forced extreme days (highest demand, highest net demand, lowest wind on a high-demand day, hottest, coldest) get weight 1. Validation (TEST_RESULTS.md): each case solved both ways, and the representative-day plan dispatched through every day of all 7 weather years.

## 5. Reliability metrics
Unserved energy (EUE), hours and days with shortfall, largest shortfall. Across 7 observed years: mean EUE and mean days short per year (an LOLE-style screen). Seven years cannot test a 0.1 day/yr standard; stated on the site.

## 6. Extreme and compound events
Real events from observed weather (Uri Feb 2021, Aug 2023 heat), so temperature, demand, wind and solar keep their observed co-occurrence. Added stress is applied through one shared temperature shift (raising demand, cutting solar, derating thermal plants together) plus user outage, wind, solar and drought settings. Not a stochastic weather generator.

## 7. Avoided emissions
Consequential, model-based: for each target year, solve the least-cost grid, then dispatch the full year with and without the project; avoided = emission difference ÷ project output. Historical average or marginal factors are not projected forward.

## 8. Lifecycle carbon
Direct combustion (EPA factors × heat rate); gas supply chain 25.3 kg CO₂e/MMBtu (derived so that a 58%-efficient combined cycle matches the IPCC AR5 median of 490 g/kWh); solar, wind, nuclear IPCC medians per kWh; new batteries 90 kg/kWh annualized over 15 years.

## 9. Reproducibility
Inputs are fixed files (`site/opt.json`, built by `pipeline/build_optimizer_inputs.py`, byte-identical on rebuild). Any website result can be reproduced with `python pipeline/opt_core.py '<params JSON>'`, using the parameters from the downloaded results file.
