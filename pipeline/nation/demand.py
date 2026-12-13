"""Daily demand models for every region (same method as the Texas model in pipeline/demand_model.py, generalised):
  A conventional       log-load ~ trend + month x weekend + holiday (no weather)
  B weather regression log-load ~ trend + piecewise-linear temperature terms + calendar (Ridge)
  C gradient boosting  LightGBM on weather + calendar, fitted to the detrended target from B
Weather = mean of the region's NOAA GHCN-Daily stations (regions.py). Train 2015-07..2023-12 (2019.. for regions whose BAs
report from later), test 2024-01..2025-12. Extra cold knots (-10, -15, -20 C) were added for northern regions.
Outputs per region: ~/data/regions/<R>_models.pkl, ~/cg/out/nation/<R>_demand.json."""
import glob
import json
import os
import pickle
import sys

import lightgbm as lgb
import numpy as np
import pandas as pd
from pandas.tseries.holiday import USFederalHolidayCalendar
from sklearn.linear_model import Ridge

sys.path.insert(0, os.path.dirname(__file__))
from regions import D, REGIONS, US48  # noqa: E402

OUT = os.path.expanduser("~/cg/out/nation")
os.makedirs(OUT, exist_ok=True)
KN = [-10, -5, 0, 5, 10, 15, 20, 25, 28, 31]
HOL = USFederalHolidayCalendar().holidays("2015-01-01", "2030-12-31")


def feats(w, idx):
    X = pd.DataFrame(index=idx)
    X["trend"] = (idx - pd.Timestamp("2020-01-01")).days / 365.25
    t = w["tmean"]
    tl = t.shift(1).bfill()
    tm = w["tmax"]
    tn = w["tmin"]
    for k in KN:
        X[f"tm_{k}"] = np.maximum(t - k, 0)
    for k in [30, 33, 36, 39]:
        X[f"tx_{k}"] = np.maximum(tm - k, 0)
    for k in [0, -5, -10, -15, -20]:
        X[f"tn_{k}"] = np.maximum(k - tn, 0)
    X["tlag"] = tl
    X["cdd"] = np.maximum(t - 18.3, 0)
    X["hdd"] = np.maximum(18.3 - t, 0)
    X["cdd_lag"] = np.maximum(tl - 18.3, 0)
    X["hdd_lag"] = np.maximum(18.3 - tl, 0)
    for d in range(6):
        X[f"dow{d}"] = (idx.dayofweek == d) * 1.0
    X["hol"] = idx.isin(HOL) * 1.0
    X["sdoy"] = np.sin(2 * np.pi * idx.dayofyear / 365.25)
    X["cdoy"] = np.cos(2 * np.pi * idx.dayofyear / 365.25)
    return X


_pq = None


def station_daily(sid):
    global _pq
    if _pq is None:
        fr = []
        for f in glob.glob(f"{D}/ghcnpq_*.parquet"):
            x = pd.read_parquet(f, columns=["ID", "DATE", "DATA_VALUE", "Q_FLAG"])
            x["ELEMENT"] = "TMAX" if "_TMAX_" in f else "TMIN"
            fr.append(x)
        _pq = pd.concat(fr)
        _pq["DATE"] = _pq.DATE.astype(str)
    g = pd.read_csv(f"{D}/ghcn_{sid}.csv", dtype=str, low_memory=False)[["DATE", "ELEMENT", "DATA_VALUE", "Q_FLAG"]]
    g = pd.concat([g[g.DATE < "20250101"], _pq[_pq.ID == sid][["DATE", "ELEMENT", "DATA_VALUE", "Q_FLAG"]]])
    g["DATA_VALUE"] = g.DATA_VALUE.astype(float)
    g = g[g.ELEMENT.isin(["TMAX", "TMIN"]) & g.Q_FLAG.isna()]
    g["DATE"] = pd.to_datetime(g.DATE)
    g = g[g.DATE >= "2015-01-01"]
    return g.pivot_table(index="DATE", columns="ELEMENT", values="DATA_VALUE") / 10


def region_weather(code):
    if code == US48:   # load-weighted mean of the 13 regional station averages (weights: 2025 energy)
        ws, wt = [], []
        for r in REGIONS:
            ws.append(region_weather(r))
            wt.append(pd.read_parquet(f"{D}/regions/{r}.parquet").load.loc["2025"].sum())
        wt = np.array(wt) / sum(wt)
        return sum(w_ * k for w_, k in zip(ws, wt)).dropna()
    st = {s: station_daily(s) for s, _ in REGIONS[code][3]}
    tmax = pd.concat({k: v.TMAX for k, v in st.items()}, axis=1, sort=True).mean(axis=1)
    tmin = pd.concat({k: v.TMIN for k, v in st.items()}, axis=1, sort=True).mean(axis=1)
    w = pd.DataFrame({"tmax": tmax, "tmin": tmin})
    w["tmean"] = (w.tmax + w.tmin) / 2
    return w


def daily_load(code):
    tz = REGIONS[code][2] if code != US48 else "America/Chicago"
    x = pd.read_parquet(f"{D}/regions/{code}.parquet")
    h = x.load.copy()
    h.index = h.index.tz_localize("UTC").tz_convert(tz)
    d = pd.DataFrame({"load_mwh": h.resample("D").sum(), "peak_mw": h.resample("D").max(), "n": h.resample("D").count()})
    d = d[d.n >= 23]
    d.index = d.index.tz_localize(None)
    return d, h


def mape(a, b):
    return float(np.mean(np.abs(a - b) / a) * 100)


def fit_region(code):
    d, h = daily_load(code)
    w = region_weather(code)
    df = d.join(w, how="inner").dropna()
    df = df[(df.index >= "2019-01-01") & (df.index < "2026-01-01")]
    X = feats(df, df.index)
    # a piecewise-temperature term is kept only if at least 20 training days lie on its far side of the knot (otherwise it is
    # not identified and extrapolates freely, e.g. the -10 C and -20 C cold terms in Texas)
    trn = df.index < "2024-01-01"
    keep = []
    for c in X.columns:
        if c.startswith("tm_") and (X.loc[trn, c] == 0).sum() < 20:     # tm_k changes slope at k: needs days below k
            continue
        if c.startswith(("tx_", "tn_")) and (X.loc[trn, c] > 0).sum() < 20:   # tail terms: need days beyond the knot
            continue
        keep.append(c)
    X = X[keep]
    excl = np.zeros(len(df), bool)
    if code == "TEX":   # Winter Storm Uri: rotating outages, observed load is not demand
        excl = (df.index >= "2021-02-10") & (df.index <= "2021-02-20")
    tr = (df.index < "2024-01-01") & ~excl
    te = df.index >= "2024-01-01"
    res, out = {}, {}
    for target in ["load_mwh", "peak_mw"]:
        y = np.log(df[target])
        XA = pd.get_dummies(pd.DataFrame({"m": df.index.month.astype(str) + "_" + (df.index.dayofweek >= 5).astype(str)}, index=df.index)).astype(float)
        XA["trend"] = X.trend
        XA["hol"] = X.hol
        pA = np.exp(Ridge(alpha=1e-3).fit(XA[tr], y[tr]).predict(XA))
        mB = Ridge(alpha=1e-3).fit(X[tr], y[tr])
        pB = np.exp(mB.predict(X))
        tcoef = mB.coef_[list(X.columns).index("trend")]
        Xc = X.drop(columns=["trend"])
        mC = lgb.LGBMRegressor(n_estimators=600, learning_rate=0.03, num_leaves=15, min_child_samples=20, subsample=0.8, subsample_freq=1,
                               colsample_bytree=0.8, verbose=-1, n_jobs=2).fit(Xc[tr], (y - tcoef * X.trend)[tr])
        pC = np.exp(mC.predict(Xc) + tcoef * X.trend)
        a = df[target]

        def lvl(p):
            q = p.copy()
            for yr in sorted(set(df.index[te].year)):
                m = te & (df.index.year == yr)
                q[m] = p[m] * a[m].mean() / p[m].mean()
            return q
        hot = df.tmax >= df.tmax[tr].quantile(0.95)
        cold = df.tmin <= df.tmin[tr].quantile(0.05)
        r = {}
        for nm, p in [("A_conventional", pA), ("B_weather_regression", pB), ("C_gradient_boosting", pC)]:
            p = pd.Series(p, index=df.index)
            pl = lvl(p)
            r[nm] = {"train_mape": mape(a[tr], p[tr]), "test_mape": mape(a[te], p[te]), "test_mape_level_adjusted": mape(a[te], pl[te]),
                     "test_hot_mape_level_adjusted": mape(a[te & hot], pl[te & hot]), "test_cold_mape_level_adjusted": mape(a[te & cold], pl[te & cold]),
                     "test_bias_pct": float((p[te].mean() / a[te].mean() - 1) * 100), "n_test": int(te.sum()), "n_hot": int((te & hot).sum()),
                     "n_cold": int((te & cold).sum())}
        res[target] = r
        out[target] = {"mB": mB, "mC": mC, "tcoef": float(tcoef), "pB": pB, "pC": pC}
    Xc = X.drop(columns=["trend"])
    contrib = out["peak_mw"]["mC"].predict(Xc[te], pred_contrib=True)
    cols = list(Xc.columns) + ["bias"]
    imp = pd.Series(np.abs(contrib).mean(0), index=cols).drop("bias")
    groups = {"Daily mean temperature (incl. lag)": [c for c in cols if c.startswith("tm_") or c in ("tlag", "cdd", "hdd", "cdd_lag", "hdd_lag")],
              "Extreme daytime heat (Tmax above 30-39 C)": [c for c in cols if c.startswith("tx_")],
              "Extreme cold (Tmin below 0 to -20 C)": [c for c in cols if c.startswith("tn_")],
              "Day of week and holidays": [c for c in cols if c.startswith("dow") or c == "hol"], "Season (day of year)": ["sdoy", "cdoy"]}
    sg = {k: float(imp[[c for c in v if c in imp.index]].sum()) for k, v in groups.items()}
    tot = sum(sg.values())
    sg = {k: round(v / tot * 100, 1) for k, v in sg.items()}
    grid = np.arange(-20, 41, 1.0)
    lo_t, hi_t = float(df.tmean.quantile(0.005)), float(df.tmean.quantile(0.995))
    grid = grid[(grid >= np.floor(lo_t)) & (grid <= np.ceil(hi_t))]

    def curve(model):
        rows = []
        for t in grid:
            ww = pd.DataFrame({"tmean": [t] * 3, "tmax": [t + 6] * 3, "tmin": [t - 6] * 3}, index=pd.date_range("2025-07-01", periods=3))
            XX = feats(ww, ww.index)[keep].iloc[[1]]
            XX["trend"] = 5.5
            for dd in range(6):
                XX[f"dow{dd}"] = 1.0 if dd == 2 else 0.0
            rows.append(float(np.exp(model.predict(XX)[0])))
        return rows
    resp = {"temp_c": grid.tolist(), "peak_mw": curve(out["peak_mw"]["mB"]), "load_gwh": [v / 1000 for v in curve(out["load_mwh"]["mB"])]}
    te_df = pd.DataFrame({"date": df.index[te].strftime("%Y-%m-%d"), "obs": df.peak_mw[te].round(0), "gbm": np.round(out["peak_mw"]["pC"][te], 0),
                          "reg": np.round(out["peak_mw"]["pB"][te], 0), "tmax": df.tmax[te].round(1)})
    js = {"validation": res, "shap_groups_peak": sg, "response": resp, "test_series": te_df.to_dict("list"),
          "trend_pct_per_year": {k: float((np.exp(out[k]["tcoef"]) - 1) * 100) for k in out},
          "span": [str(df.index.min().date()), str(df.index.max().date())], "n_days": len(df),
          "stations": [lab for _, lab in REGIONS[code][3]] if code in REGIONS else []}
    pickle.dump({"out": {k: {kk: vv for kk, vv in v.items() if kk in ("mB", "mC", "tcoef")} for k, v in out.items()}, "weather": w, "daily": df, "cols": keep},
                open(f"{D}/regions/{code}_models.pkl", "wb"))
    json.dump(js, open(f"{OUT}/{code}_demand.json", "w"))
    return code, {t: round(res[t]["C_gradient_boosting"]["test_mape"], 2) for t in res}, {t: round(res[t]["A_conventional"]["test_mape"], 2) for t in res}


if __name__ == "__main__":
    codes = sys.argv[1:] or list(REGIONS) + [US48]
    for c in codes:
        print(fit_region(c), flush=True)
