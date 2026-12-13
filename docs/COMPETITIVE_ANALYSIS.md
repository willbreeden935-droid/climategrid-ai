# Competitive analysis (updated v0.3; first pass, verify before citing)

Combining climate projections with power-system planning is **not new**. ClimateGrid AI's possible contribution is narrower: putting climate-adjusted demand, a live and reproducible capacity optimizer, extreme-weather stress tests, demand-side alternatives (with their limits), and lifecycle carbon into one explainable, free, browser-based tool for non-specialists. Nothing on this page has been checked against vendors' current feature lists; verify before citing.

| Category | Examples | What they do | Where ClimateGrid differs | Where they are far ahead |
|---|---|---|---|---|
| Commercial capacity expansion / production cost | Energy Exemplar PLEXOS, Hitachi Energy, Aurora Energy Research | Utility-grade nodal/zonal models, market forecasts | Runs in a browser in a second; plain-language outputs; lifecycle carbon; free | Network detail, unit commitment, market rules, data curation, support |
| Open-source system models | PyPSA, GenX, ReEDS, Cambium (NREL), OSeMOSYS | Research-grade optimization | No coding; built-in climate-demand link and stress tests | Scope, peer review, community, validation |
| Climate physical-risk analytics | Jupiter Intelligence, First Street, XDI | Asset hazard scores | System-level planning and avoided infrastructure | Hazard science, asset coverage |
| Grid data platforms | Grid Status, EIA Grid Monitor | Real-time and historical grid data | Planning and scenarios, not monitoring | Data freshness, breadth |
| DER / VPP platforms | VPP software vendors, utility DR programs | Operate flexible demand | Long-term value with participation, rebound and duration limits | Real operations, telemetry |
| Utility IRPs | Integrated resource plans | Official plans | Climate-adjusted demand and multi-weather-year checks are explicit | Authority, local data, stakeholder process |

**Honest position:** a teaching and screening tool, not a substitute for a utility-grade study. Its value is transparency (every number traceable, every run reproducible in Python) and accessibility.

Customer hypotheses (to test): (1) municipal utilities and co-ops without modeling teams; (2) state energy offices and PUC staff reviewing IRPs; (3) large energy users and data-center developers assessing flexibility value; (4) climate-focused investors; (5) universities (teaching). Willingness to pay: unknown.
