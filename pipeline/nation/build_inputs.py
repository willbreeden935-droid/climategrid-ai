"""Optimizer + page inputs for every region of the Lower 48: site/regions/<R>.json and site/regions/index.json.
Same content and method as the Texas-only opt.json (see pipeline/build_optimizer_inputs.py), per region, plus:
  hydro   observed conventional-hydro output (3-h mean MW); the optimizer may reshape it within each day's observed energy
  other   observed geothermal/biomass/other output, taken as a fixed profile (emissions not counted: assumption)
  import_cap_mw  99th percentile of observed hourly net imports 2019-2025 (EIA-930 interchange)
  defaults       regional delivered gas and coal prices (EIA-923 2025, fuel-weighted)
  display        demand-model validation, climate scenarios, history and data-quality notes for the web pages
Lower 48 (US48): sum of the 13 regions on one copper plate (no transmission limits between regions; labelled on the site).
Run after build_hourly.py, demand.py, history.py, climate.py."""
import json
import os
import sys

import numpy as np
import pandas as pd
from sklearn.cluster import KMeans

sys.path.insert(0, os.path.dirname(__file__))
from climate import load_models, predictor  # noqa: E402
from costs import atb_costs  # noqa: E402
from demand import OUT, feats  # noqa: E402
from fleet import existing_fleet, heat_rates_and_prices  # noqa: E402
from regions import D, REGIONS, US48, station_coords  # noqa: E402

SITE = os.path.join(os.path.dirname(__file__), "..", "..", "site", "regions")
os.makedirs(SITE, exist_ok=True)
STEP, SPD = 3, 8
YEARS = list(range(2019, 2026))
N_CLUSTERS = 12
CPI_2022_TO_2024 = 313.689 / 292.655
NAT = heat_rates_and_prices(US48, 2025)
SC = station_coords()


def tz_of(code):
    return REGIONS[code][2] if code in REGIONS else "America/Chicago"


def sensitivity(code):
    """per-day climate sensitivity of demand: ratio(dT) = 1 + a dT + b dT^2 through the ensemble at +1 C and +3 C"""
    P = load_models(code)
    predict = predictor(P["out"], P["cols"])
    w = P["weather"][["tmean", "tmax", "tmin"]]
    w = w[(w.index >= "2018-12-01") & (w.index < "2026-01-01")].dropna()

    def shifted(dt):
        x = w.copy()
        for c in ["tmean", "tmax", "tmin"]:
            x[c] = x[c] + dt
        return x
    p0 = predict(w)
    r1 = predict(shifted(1.0)) / p0 - 1
    r3 = predict(shifted(3.0)) / p0 - 1
    b = (r3 - 3 * r1) / 6.0
    return pd.DataFrame({"a": r1 - b, "b": b}, index=w.index), P, predict, w


def hourly_utc(code, cache={}):
    """hourly UTC frame with load (Uri-adjusted in TEX), cf, hydro, other, interchange"""
    if code in cache:
        return cache[code]
    x = pd.read_parquet(f"{D}/regions/{code}.parquet")[["load", "solar", "wind", "hydro_mw", "other_mw", "interchange"]].copy()
    note = None
    if code == "TEX":
        sens, P, predict, w = sensitivity("TEX")
        M = P["out"]
        uri = pd.date_range("2021-02-10", "2021-02-20")
        tr = (uri - pd.Timestamp("2020-01-01")).days / 365.25
        Xu = feats(w, w.index)[P["cols"]].loc[uri]
        pred = pd.Series(0.5 * np.exp(M["load_mwh"]["mC"].predict(Xu.drop(columns=["trend"]))) + 0.5 * np.exp(M["load_mwh"]["mB"].predict(Xu.assign(trend=tr.values))), index=uri)
        loc = x.index.tz_localize("UTC").tz_convert(tz_of(code))
        dd = loc.tz_localize(None).normalize()
        obs = x.load.groupby(dd).sum()
        fac = (pred / obs.reindex(uri)).clip(lower=1.0)
        m = dd.isin(uri)
        obs_peak = float(x.load[m].max())
        x.loc[m, "load"] = x.load[m].values * fac.reindex(dd[m]).values
        note = {"days": [str(d.date()) for d in uri], "scale": [round(float(v), 3) for v in fac.values], "observed_peak_mw": obs_peak,
                "estimated_peak_mw": float(x.load[m].max())}
    cache[code] = (x, note)
    return cache[code]


def year_frames(code):
    if code == US48:
        parts = [hourly_utc(c)[0] for c in REGIONS]
        x = pd.read_parquet(f"{D}/regions/{US48}.parquet")[["solar", "wind", "interchange"]].copy()
        for k in ["load", "hydro_mw", "other_mw"]:
            x[k] = sum(p[k] for p in parts)
        note = hourly_utc("TEX")[1]
    else:
        x, note = hourly_utc(code)
    x = x.copy()
    x.index = x.index.tz_localize("UTC").tz_convert(tz_of(code))
    out = {}
    for y in YEARS:
        idx = pd.date_range(f"{y}-01-01 00:00", f"{y}-12-31 23:00", freq="h", tz=tz_of(code))
        z = x[~x.index.duplicated()].reindex(idx).interpolate(limit_direction="both").iloc[:365 * 24]
        out[y] = z
    return out, note, x


def agg3(v):
    n = len(v) // STEP
    return v[:n * STEP].reshape(n, STEP).mean(1)


def build(code, ATB_COST):
    frames, uri_note, xloc = year_frames(code)
    if code == US48:   # load-weighted regional sensitivities
        sa, sb, wts = 0, 0, 0
        for c in REGIONS:
            s, _, _, _ = sensitivity(c)
            dl = hourly_utc(c)[0].load
            dl.index = dl.index.tz_localize("UTC").tz_convert("America/Chicago")
            e = dl.groupby(dl.index.tz_localize(None).normalize()).sum().reindex(s.index).ffill()
            sa = sa + s.a * e
            sb = sb + s.b * e
            wts = wts + e
        sens = pd.DataFrame({"a": sa / wts, "b": sb / wts})
        P = load_models(US48)
    else:
        sens, P, _, _ = sensitivity(code)
    w = P["weather"]
    series = {}
    for y, z in frames.items():
        days = pd.date_range(f"{y}-01-01", periods=365)
        sd = sens.reindex(days).ffill().bfill()
        series[y] = dict(load=agg3(z.load.values), solar=agg3(z.solar.values), wind=agg3(z.wind.values), hydro=agg3(z.hydro_mw.values),
                         other=agg3(z.other_mw.values), a=sd.a.values, b=sd.b.values, month=days.month.values,
                         tmin=w.tmin.reindex(days).ffill().bfill().values, tmax=w.tmax.reindex(days).ffill().bfill().values)
    fleet = {str(Y): {k: round(v, 1) for k, v in existing_fleet(code, Y).items()} for Y in range(2026, 2061)}
    fnow = existing_fleet(code, 2026)

    def rep_days(y):
        s = series[y]
        L, So, Wi, Hy, Ot = (s[k].reshape(365, SPD) for k in ["load", "solar", "wind", "hydro", "other"])
        net = L - fnow["solar"] * So - fnow["wind"] * Wi - Hy - Ot
        forced = {"highest demand": int(L.max(1).argmax()), "highest demand after solar and wind": int(net.max(1).argmax())}
        top = np.argsort(L.max(1))[-30:]
        forced["least wind on a high-demand day"] = int(top[Wi[top].mean(1).argmin()])
        forced["coldest day"] = int(np.argmin(s["tmin"]))
        forced["hottest day"] = int(np.argmax(s["tmax"]))
        fd = sorted(set(forced.values()))
        rest = np.array([d for d in range(365) if d not in fd])
        feat = np.hstack([L[rest] / L.mean(), So[rest], Wi[rest], Hy[rest] / max(L.mean(), 1)])
        km = KMeans(n_clusters=N_CLUSTERS, n_init=20, random_state=0).fit(feat)
        reps = []
        for k in range(N_CLUSTERS):
            m = np.where(km.labels_ == k)[0]
            dist = ((feat[m] - km.cluster_centers_[k]) ** 2).sum(1)
            reps.append([int(rest[m[dist.argmin()]]), int(len(m)), "typical"])
        for lab, d in forced.items():
            if d in [r[0] for r in reps if r[2] != "typical"]:
                continue
            reps.append([d, 1, lab])
        reps.sort()
        assert sum(r[1] for r in reps) == 365
        return [{"day": r[0], "weight": r[1], "kind": r[2], "date": str((pd.Timestamp(f"{y}-01-01") + pd.Timedelta(days=r[0])).date())} for r in reps]

    cl = json.load(open(f"{OUT}/{code}_climate.json"))
    dT = {s: np.mean([v for v in cl["deltas_c"][s].values()], axis=0).round(3).tolist() for s in cl["deltas_c"]}
    hr = heat_rates_and_prices(code, 2025)
    pick = lambda k: round(hr[k] if hr[k] else NAT[k], 2)  # noqa: E731
    imp = -xloc.interchange[(xloc.index.year >= 2019) & (xloc.index.year <= 2025)]
    imp_cap = float(max(np.percentile(imp, 99), 0))
    tco = P["out"]["load_mwh"]["tcoef"]
    dm = json.load(open(f"{OUT}/{code}_demand.json"))
    hist = json.load(open(f"{OUT}/history.json"))[code]
    qual = json.load(open(f"{D}/regions/quality.json"))[code]
    s25 = frames[2025].load
    name = REGIONS[code][0] if code in REGIONS else "Lower 48 (all 13 regions)"
    out = dict(
        version="opt-2", region=code, region_name=name, region_desc=REGIONS[code][1] if code in REGIONS else "All EIA-930 balancing authorities in the contiguous US",
        timezone=tz_of(code), step_hours=STEP, steps_per_day=SPD, years=YEARS,
        series={str(y): {"load": np.round(s["load"]).astype(int).tolist(), "solar": np.round(s["solar"] * 1000).astype(int).tolist(),
                         "wind": np.round(s["wind"] * 1000).astype(int).tolist(), "hydro": np.round(s["hydro"]).astype(int).tolist(),
                         "other": np.round(s["other"]).astype(int).tolist(), "sa": np.round(s["a"] * 1e5).astype(int).tolist(),
                         "sb": np.round(s["b"] * 1e5).astype(int).tolist(), "month": s["month"].tolist()} for y, s in series.items()},
        series_scale={"load": "MW", "solar": "capacity factor x1000", "wind": "capacity factor x1000", "hydro": "MW", "other": "MW",
                      "sa": "x1e-5 per C", "sb": "x1e-5 per C^2"},
        rep_days={str(y): rep_days(y) for y in YEARS},
        level_to_2025={str(y): round(float(np.exp(tco * (2025 - y))), 4) for y in YEARS},
        uri=uri_note,
        cmip6_dT_month={"ssp245": dT["ssp245"], "ssp585": dT["ssp585"], "models": cl["models"],
                        "note": "ensemble-mean monthly warming 2045-2054 vs 2005-2014 at the region's station cells; scaled by (year-2020)/40"},
        fleet=fleet,
        existing_heat_rate={"CCGT": pick("CCGT"), "OCGT": 10.5, "gas_steam": pick("gas_steam"), "coal": pick("coal"),
                            "source": "EIA-923 via PUDL 2025, generation-weighted unit heat rates in the region (US average where the region has none); "
                                      "peakers not reported, 10.5 is an assumption"},
        cost=ATB_COST, cost_dollar_year=2024,
        defaults=dict(gas_usd_mmbtu=pick("gas_price"), coal_usd_mmbtu=pick("coal_price"), existing_fom={"coal": 45.0, "gas": 20.0}),
        import_cap_mw=round(imp_cap, 0),
        lca_g_kwh={"solar": 48, "wind": 11, "nuclear": 12, "hydro": 24},
        display=dict(demand=dm, climate={k: v for k, v in cl.items() if k != "deltas_c"}, history=hist, quality=qual,
                     sample_hourly={"start": str(s25.index[0])[:16], "mw": [int(v) for v in s25.values]},
                     stations=[[lab, round(SC[s][0], 2), round(SC[s][1], 2)] for s, lab in (REGIONS[code][3] if code in REGIONS else [])],
                     tmax_daily={"start": "2016-01-01", "c": [None if np.isnan(v) else int(round(v)) for v in
                                                              w.tmax.reindex(pd.date_range("2016-01-01", "2025-12-31")).interpolate(limit=3).values]}),
    )
    path = os.path.join(SITE, f"{code}.json")
    json.dump(rnd(out), open(path, "w"), separators=(",", ":"))
    # linearised climate ratio vs full model, 2025 weather, SSP2-4.5 2050 (regions only)
    chk_err = None
    if code in REGIONS:
        import glob
        fs = glob.glob(f"{D}/regions/{code}_ratio_ssp245_2050_*.csv")
        chk = pd.concat([pd.read_csv(f, index_col=0, parse_dates=True).r for f in fs], axis=1).mean(axis=1).reindex(pd.date_range("2025-01-01", periods=365))
        s = series[2025]
        dd = (np.array(dT["ssp245"]) * 30 / 40)[s["month"] - 1]
        approx = 1 + s["a"] * dd + s["b"] * dd ** 2
        ok = ~np.isnan(chk.values)
        chk_err = float(np.mean(np.abs(approx[ok] - chk.values[ok])))
    return dict(region=code, name=name, kb=round(os.path.getsize(path) / 1024), peak_gw=round(float(max(series[2025]["load"])) / 1000, 1),
                twh=round(float(series[2025]["load"].sum() * STEP / 1e6), 1), import_cap_gw=round(imp_cap / 1000, 1), ratio_check=chk_err,
                gas=out["defaults"]["gas_usd_mmbtu"], dm=dm["validation"]["peak_mw"]["C_gradient_boosting"]["test_mape_level_adjusted"],
                dm_a=dm["validation"]["peak_mw"]["A_conventional"]["test_mape_level_adjusted"])


def rnd(o, nd=3):
    if isinstance(o, dict):
        return {str(k): rnd(v, nd) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [rnd(v, nd) for v in o]
    if isinstance(o, (float, np.floating)):
        return None if (np.isnan(o) or np.isinf(o)) else round(float(o), nd)
    if isinstance(o, np.integer):
        return int(o)
    return o


if __name__ == "__main__":
    ATB_COST = atb_costs()
    codes = sys.argv[1:] or list(REGIONS) + [US48]
    rows = []
    for c in codes:
        r = build(c, ATB_COST)
        rows.append(r)
        print(r, flush=True)
    idx = os.path.join(SITE, "index.json")
    old = json.load(open(idx)) if os.path.exists(idx) else {}
    reg = {r["region"]: r for r in old.get("regions", [])}
    for r in rows:
        reg[r["region"]] = {k: r[k] for k in ["region", "name", "peak_gw", "twh", "import_cap_gw", "gas", "dm", "dm_a"]}
    order = list(REGIONS) + [US48]
    json.dump({"regions": [reg[k] for k in order if k in reg]}, open(idx, "w"), indent=1)
