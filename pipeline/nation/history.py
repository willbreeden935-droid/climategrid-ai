"""Annual demand, peak, generation mix and carbon intensity per region, 2019-2025 (EIA-930 via PUDL) -> ~/cg/out/nation/history.json.
Carbon intensity of generation in the region (not of consumption: imports are not traced). Direct factors: coal 0.944, gas 0.396
(fleet-average heat-rate assumption), oil 0.75 t/MWh; lifecycle adds IPCC AR5 medians (same factors as the Texas build)."""
import json
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(__file__))
from regions import D, REGIONS, US48, ba_region  # noqa: E402

BAR = ba_region()
F_DIR = {"coal": 0.944, "gas": 0.198 / 0.50, "oil": 0.75}
F_LCA = {"coal": 0.820, "gas": 0.490, "nuclear": 0.012, "solar": 0.048, "wind": 0.011, "hydro": 0.024, "oil": 0.75}
MAP = {"coal": "coal", "gas": "gas", "nuclear": "nuclear", "oil": "oil", "hydro": "hydro", "hydro_excluding_pumped_storage": "hydro"}
rows = []
for y in range(2019, 2026):
    g = pd.read_parquet(f"{D}/gen.parquet", columns=["balancing_authority_code_eia", "generation_energy_source", "net_generation_adjusted_mwh"],
                        filters=[("datetime_utc", ">=", pd.Timestamp(f"{y}-01-01")), ("datetime_utc", "<", pd.Timestamp(f"{y + 1}-01-01"))])
    s = g.generation_energy_source.astype(str)
    fb = np.where(s.str.startswith("solar"), "solar", np.where(s.str.startswith("wind"), "wind", np.where(s.str.contains("storage"), "storage", "other")))
    g["k"] = s.map(MAP).fillna(pd.Series(fb, index=g.index))
    g["region"] = g.balancing_authority_code_eia.astype(str).map(BAR)
    a = g.groupby(["region", "k"]).net_generation_adjusted_mwh.sum().clip(lower=0) / 1e6
    a = a.unstack(fill_value=0).drop(columns=["storage"], errors="ignore")
    a.loc[US48] = a.loc[list(REGIONS)].sum()
    for r, mix in a.iterrows():
        if r not in REGIONS and r != US48:
            continue
        x = pd.read_parquet(f"{D}/regions/{r}.parquet").load
        x = x[(x.index >= f"{y}-01-01") & (x.index < f"{y + 1}-01-01")]
        m = {k: float(v) for k, v in mix.items()}
        tot = sum(m.values())
        rows.append(dict(region=r, year=y, demand_twh=float(x.sum() / 1e6), peak_gw=float(x.max() / 1000), mix=m,
                         ci_direct=sum(m[k] * F_DIR.get(k, 0) for k in m) / tot * 1000, ci_lca=sum(m[k] * F_LCA.get(k, 0) for k in m) / tot * 1000))
    print(y, flush=True)
out = {}
for r in rows:
    out.setdefault(r.pop("region"), []).append(r)
os.makedirs(os.path.expanduser("~/cg/out/nation"), exist_ok=True)
json.dump(out, open(os.path.expanduser("~/cg/out/nation/history.json"), "w"))
for k, v in out.items():
    print(k, [(h["year"], round(h["ci_lca"]), round(h["demand_twh"])) for h in v][-1])
