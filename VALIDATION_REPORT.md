# Validation report (v0.1, built 2026-12-12)

## Demand models — out of sample (Jan 2024 – Dec 2026, 1,069 days)
MAPE = mean absolute percentage error. "Level adjusted" rescales each test year's mean to the observed mean, isolating weather skill from growth-forecast error. Hot/cold = days beyond the 95th/5th percentile of training Tmax/Tmin.

| Daily peak | Raw | Level adj. | Hottest days | Coldest days |
|---|---|---|---|---|
| A Conventional (no weather) | 8.4% | 7.9% | 3.5% | 15.0% |
| B Weather regression | 5.4% | 3.5% | 4.0% | 3.8% |
| C Gradient boosting | 5.3% | 3.3% | 3.9% | 3.2% |

| Daily energy | Raw | Level adj. | Hottest | Coldest |
|---|---|---|---|---|
| A | 7.2% | 6.2% | 3.7% | 13.4% |
| B | 5.5% | 2.6% | 3.0% | 2.8% |
| C | 5.5% | 2.4% | 2.8% | 2.7% |

Findings: weather information halves error versus a calendar model and matters most on cold days. All models under-forecast 2024–26 by about 5% because ERCOT growth accelerated (data centers, industry); growth, not weather, dominates raw error. Training trend: +2.9%/yr energy, +2.5%/yr peak.

SHAP (peak model): daily mean temperature 39.5%, extreme heat 37.2%, weekday/holidays 14.5%, season 7.4%, extreme cold 1.4%.

## Climate effect (ensemble of models B and C, 3 CMIP6 models)
SSP2-4.5 by 2050: summer +1.5 °C (0.8–1.9), annual energy +3.0% (2.5–3.3), average annual peak +2.6% (1.1–3.7). SSP5-8.5 by 2050 is within the same range given sampled years.

## Planning strategies (2050, SSP2-4.5, +2%/yr demand)
| | 1 Conventional | 2 Climate-aware | 3 + Flexible demand | 4 + Full carbon |
|---|---|---|---|---|
| Yearly cost ($B) | 17.7 | 17.6 | 17.1 | 22.3 |
| Up-front build ($B) | 78.6 | 79.9 | 73.6 | 204.6 |
| Lifecycle CO2 (Mt/yr) | 206 | 202 | 197 | 57 |
| New gas (GW) | 43.2 | 42.0 | 36.3 | 0 |
| Unserved, 2025-like year (GWh) | 0 | 0 | 0 | 0 |
| Unserved, 2023-like record heat (GWh) | 420 | 511 | 878 | 2,332 |

Findings:
- Flexible demand and efficiency avoid ~6 GW of new gas and ~$6B of up-front capital and save ~$0.5B a year under equal reliability rules.
- Climate adjustment raises 2050 lifecycle emissions by ~10 Mt/yr versus a no-warming plan (strategy 1 vs a no-climate world).
- Pricing lifecycle carbon cuts emissions ~72% for ~27% higher annual cost.
- **Every plan that is optimized on one weather year falls short in a 2023-like record-heat year**, and the cleaner, more flexible plans fall shorter (4-hour flexibility and batteries cannot cover multi-day heat). This is the most important limitation and the top roadmap item: multi-weather-year optimization.
- Strategy 1 shows no shortfall in a normal year because the ~2% climate effect on peak fits inside a 15% reserve margin in Texas; the result may differ in regions with lower AC saturation.

## Not yet validated
Hourly peak timing; optimizer against ERCOT's own long-term studies; cost data against NREL ATB (US); climate deltas against more models.
