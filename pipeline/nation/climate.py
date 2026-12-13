"""CMIP6 (NASA NEX-GDDP) monthly warming per region and the resulting change in demand (same delta method as the Texas build):
delta(model, scenario, month) = mean of 6 sampled years 2045-2054 minus 6 sampled years 2005-2014, averaged over the grid cells
of the region's stations; warming relative to observed 2016-2025 weather is scaled linearly, delta_Y = delta x (Y-2020)/40 (assumption).
Lower 48: load-weighted mean of the regional deltas. Writes ~/cg/out/nation/<R>_climate.json and ~/data/regions/<R>_ratio_*.csv."""
import glob
import json
import os
import pickle
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(__file__))
from demand import OUT, feats  # noqa: E402
from regions import D, REGIONS, US48  # noqa: E402


def cmip_monthly():
    recs = []
    for f in glob.glob(f"{D}/cmip6n/*.csv"):
        m, s, v, y = os.path.basename(f)[:-4].split("_")
        x = pd.read_csv(f, index_col=0)
        x["month"] = [int(str(i)[5:7]) for i in x.index]
        mm = x.groupby("month").mean()
        for mo, row in mm.iterrows():
            for sid, val in row.items():
                recs.append((m, s, int(y), mo, sid, val))
    return pd.DataFrame(recs, columns=["model", "scen", "year", "month", "sid", "t"])


def deltas_for(r, ids):
    x = r[r.sid.isin(ids)].groupby(["model", "scen", "year", "month"]).t.mean().reset_index()
    base = x[x.scen == "historical"].groupby(["model", "month"]).t.mean()
    return {s: (x[x.scen == s].groupby(["model", "month"]).t.mean() - base).unstack() for s in ["ssp245", "ssp585"]}


def load_models(code):
    return pickle.load(open(f"{D}/regions/{code}_models.pkl", "rb"))


def predictor(M, cols):
    def predict(wx, target="load_mwh", trend=5.5):
        X = feats(wx, wx.index)[cols]
        Xc = X.drop(columns=["trend"])
        X["trend"] = trend
        return 0.5 * np.exp(M[target]["mC"].predict(Xc)) + 0.5 * np.exp(M[target]["mB"].predict(X))
    return predict


def run(code, deltas):
    P = load_models(code)
    predict = predictor(P["out"], P["cols"])
    w = P["weather"][["tmean", "tmax", "tmin"]]
    w = w[(w.index >= "2016-01-01") & (w.index < "2026-01-01")].dropna()
    basel = {t: predict(w, t) for t in ["load_mwh", "peak_mw"]}

    def summarize(pl, pp):
        s = pd.DataFrame({"e": pl, "p": pp}, index=w.index)
        yr = s.groupby(s.index.year)
        return yr.e.sum(), yr.p.max()
    bE, bP = summarize(basel["load_mwh"], basel["peak_mw"])
    res = {"deltas_c": {s: {m: [round(v, 2) for v in deltas[s].loc[m].values] for m in deltas[s].index} for s in deltas}, "scen": {}}
    for s in deltas:
        for Y in [2030, 2035, 2040, 2050]:
            f = (Y - 2020) / 40
            pm = []
            for m in deltas[s].index:
                dm = deltas[s].loc[m] * f
                wx = w.copy()
                add = wx.index.month.map(dm).values
                for c in ["tmean", "tmax", "tmin"]:
                    wx[c] = wx[c] + add
                pe, pp = predict(wx, "load_mwh"), predict(wx, "peak_mw")
                E, Pk = summarize(pe, pp)
                pm.append({"energy_pct": float((E / bE - 1).mean() * 100), "peak_pct_mean": float((Pk / bP - 1).mean() * 100),
                           "peak_1in10_pct": float((np.percentile(Pk, 90) / np.percentile(bP, 90) - 1) * 100),
                           "dT_jja": float(dm[[6, 7, 8]].mean()), "dT_ann": float(dm.mean())})
                if Y == 2050 and s == "ssp245":
                    rr = pd.Series(pe / basel["load_mwh"], index=w.index)
                    rr[rr.index.year == 2025].to_frame("r").to_csv(f"{D}/regions/{code}_ratio_{s}_{Y}_{m}.csv")
            pm = pd.DataFrame(pm)
            res["scen"][f"{s}_{Y}"] = {k: {"mean": round(pm[k].mean(), 2), "min": round(pm[k].min(), 2), "max": round(pm[k].max(), 2)} for k in pm.columns}
    res["models"] = list(deltas["ssp245"].index)
    res["baseline_years"] = "2016-2025 observed weather"
    json.dump(res, open(f"{OUT}/{code}_climate.json", "w"), indent=1)
    return res


if __name__ == "__main__":
    r = cmip_monthly()
    n = r.groupby(["model", "scen"]).year.nunique()
    assert (n == 6).all() and len(n) == 9, n
    allD = {}
    for code in REGIONS:
        allD[code] = deltas_for(r, [s for s, _ in REGIONS[code][3]])
    wt = {c: pd.read_parquet(f"{D}/regions/{c}.parquet").load.loc["2025"].sum() for c in REGIONS}
    tot = sum(wt.values())
    allD[US48] = {s: sum(allD[c][s] * (wt[c] / tot) for c in REGIONS) for s in ["ssp245", "ssp585"]}
    for code in list(REGIONS) + [US48]:
        res = run(code, allD[code])
        print(code, {k: res["scen"][k]["peak_pct_mean"]["mean"] for k in ["ssp245_2050", "ssp585_2050"]},
              {k: res["scen"][k]["dT_ann"]["mean"] for k in ["ssp245_2050"]}, flush=True)
