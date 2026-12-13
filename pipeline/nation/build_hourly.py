"""Hourly observed series for every EIA-930 region of the Lower 48 (EIA-930 via PUDL), UTC:
  load       sum of BA demand (EIA-adjusted, which fills reporting gaps)                     [observed]
  solar/wind sum of BA net generation, and capacity factor = generation / EIA-860 capacity in operation that month
  hydro      conventional hydro generation (EIA's 'hydro' before mid-2024 includes pumped-storage net output)
  other      geothermal, biomass, waste and 'other' generation, used as a fixed profile in the optimizer
  interchange  net interchange (positive = exports)
A BA's gaps are interpolated only inside its reporting life; before it starts / after it merges (e.g. AEC into SOCO in
2021, EEI and GLHB into MISO) it contributes zero, because its load is then reported by the BA that absorbed it.
Writes ~/data/regions/<REGION>.parquet (and US48 = sum of all 13 regions)."""
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(__file__))
from regions import D, REGIONS, US48, ba_region  # noqa: E402

OUT = f"{D}/regions"
os.makedirs(OUT, exist_ok=True)
T0, T1 = "2018-12-30", "2026-01-03"
BAR = ba_region()


def ba_pivot(df, col):
    p = df.pivot_table(index="datetime_utc", columns="balancing_authority_code_eia", values=col, aggfunc="sum")
    p = p.reindex(pd.date_range(T0, T1, freq="h"))
    return p.interpolate(limit_area="inside").fillna(0.0)


o = pd.read_parquet(f"{D}/ops.parquet", columns=["balancing_authority_code_eia", "datetime_utc", "demand_adjusted_mwh", "interchange_adjusted_mwh"])
o = o[(o.datetime_utc >= T0) & (o.datetime_utc <= T1)]
o["datetime_utc"] = pd.to_datetime(o.datetime_utc)
load = ba_pivot(o, "demand_adjusted_mwh")
# BA-level outliers (zeros or day-long dropouts that EIA's adjustment missed): off by more than half from the BA's centred
# one-week median -> interpolated. Only inside each BA's reporting life (zeros outside it are real: the BA did not exist).
_med = load.rolling(169, center=True, min_periods=24).median()
_bad = ((load < 0.5 * _med) | (load > 2 * _med)) & (_med > 0)
BA_REPAIRED = int(_bad.sum().sum())
load = load.mask(_bad).interpolate(limit_area="inside").fillna(0.0)
inter = ba_pivot(o, "interchange_adjusted_mwh")

SRC = ["solar", "solar_w_integrated_battery_storage", "solar_wo_integrated_battery_storage", "wind", "wind_w_integrated_battery_storage",
       "wind_wo_integrated_battery_storage", "hydro", "hydro_excluding_pumped_storage", "other", "geothermal"]
g = pd.read_parquet(f"{D}/gen.parquet", columns=["datetime_utc", "balancing_authority_code_eia", "generation_energy_source", "net_generation_adjusted_mwh"],
                    filters=[("datetime_utc", ">=", pd.Timestamp(T0)), ("datetime_utc", "<=", pd.Timestamp(T1)), ("generation_energy_source", "in", SRC)])
g = g.dropna(subset=["net_generation_adjusted_mwh"])
g["datetime_utc"] = pd.to_datetime(g.datetime_utc)
src = g.generation_energy_source.astype(str)
g["k"] = np.select([src.str.startswith("solar"), src.str.startswith("wind"), src.isin(["hydro", "hydro_excluding_pumped_storage"]),
                    src.isin(["other", "geothermal"])], ["solar", "wind", "hydro", "other"], "x")
g = g[g.k != "x"]
gen = {k: ba_pivot(g[g.k == k], "net_generation_adjusted_mwh") for k in ["solar", "wind", "hydro", "other"]}

gens = pd.read_parquet(f"{D}/gens.parquet", columns=["balancing_authority_code_eia", "report_date", "fuel_type_code_pudl", "capacity_mw",
                                                      "generator_operating_date", "generator_retirement_date", "operational_status"])
gens["report_date"] = pd.to_datetime(gens.report_date)
last = gens[(gens.report_date == gens.report_date.max()) & (gens.operational_status != "proposed")].copy()
last["region"] = last.balancing_authority_code_eia.map(BAR)
months = pd.date_range("2018-12-01", "2026-01-01", freq="MS")


def cap_by_month(sel):
    od = pd.to_datetime(sel.generator_operating_date)
    rd = pd.to_datetime(sel.generator_retirement_date)
    return pd.Series([sel.capacity_mw[(od <= m) & (rd.isna() | (rd > m))].sum() for m in months], index=months)


def region_frame(bas, caps):
    cols = lambda p: p[[b for b in bas if b in p.columns]].sum(axis=1)  # noqa: E731
    x = pd.DataFrame({"load": cols(load), "interchange": cols(inter)})
    for k, p in gen.items():
        x[k + "_mw"] = cols(p).clip(lower=0)
    mi = x.index.to_period("M").to_timestamp()
    for k in ["solar", "wind"]:
        c = caps[k].reindex(mi).values
        x[k + "_cap"] = c
    return x


frames = {}
for r in REGIONS:
    bas = [b for b, rr in BAR.items() if rr == r]
    caps = {k: cap_by_month(last[(last.region == r) & (last.fuel_type_code_pudl == k)]) for k in ["solar", "wind"]}
    frames[r] = region_frame(bas, caps)
frames[US48] = sum(frames.values())

# ---- data-quality rules for capacity factors (documented in docs/DATA_CATALOG.md) ----
# EIA-930 solar reporting was incomplete in several BAs in early years (generation reported for only part of the fleet that
# EIA-860 lists), which shows up as implausibly low annual capacity factors. A region-year is accepted when its annual CF is
# inside a plausible band; otherwise its hourly shape is kept and its level is rescaled to the mean of the region's accepted years.
# A region with no accepted year (or under 1 GW installed) borrows a neighbour's profile for the same hours.
BAND = {"solar": (0.14, 0.34), "wind": (0.18, 0.50)}
BORROW = {"solar": {"NY": "MIDA", "NE": "MIDA"}, "wind": {"CAR": "MIDA", "SE": "MIDW", "TEN": "MIDW", "FLA": "MIDW"}}
WIND_BORROW_SCALE = 0.7   # assumption: south-eastern onshore wind resource is weaker than the donor region's
YRS = range(2019, 2026)
quality = {}
for r, x in frames.items():
    q = {}
    for k in ["solar", "wind"]:
        cf = (x[k + "_mw"] / x[k + "_cap"].replace(0, np.nan)).fillna(0).clip(0, 1)
        ann = cf.groupby(cf.index.year).mean()
        ok = [y for y in YRS if BAND[k][0] <= ann.get(y, 0) <= BAND[k][1]]
        rescaled = []
        if ok and x[k + "_cap"]["2025-12-01"].iloc[0] >= 1000:
            target = float(np.mean([ann[y] for y in ok]))
            for y in YRS:
                if y not in ok:
                    m = cf.index.year == y
                    cf[m] = (cf[m] * target / max(ann[y], 1e-6)).clip(0, 1)
                    rescaled.append(y)
            q[k] = dict(kind="observed" if not rescaled else "observed shape; level estimated in " + ", ".join(map(str, rescaled)),
                        label="obs" if not rescaled else "est", accepted_years=ok)
        else:
            q[k] = dict(kind="borrowed", label="est")
        x[k] = cf
    quality[r] = q
for r, x in frames.items():
    for k in ["solar", "wind"]:
        if r != US48 and quality[r][k]["kind"] == "borrowed":
            donor = BORROW[k][r]
            sc = WIND_BORROW_SCALE if k == "wind" else 1.0
            x[k] = (frames[donor][k] * sc).clip(0, 1)
            quality[r][k] = dict(kind=f"borrowed from {donor}" + (f" x{sc} (assumption: weaker resource)" if sc != 1 else ""), label="est", donor=donor)
for r, x in frames.items():
    # isolated bad load hours: zero or >40% off the centred 25-hour median -> interpolated
    med = x.load.rolling(25, center=True, min_periods=5).median()
    bad = (x.load <= 0) | ((x.load - med).abs() > 0.4 * med)
    x.loc[bad, "load"] = np.nan
    x["load"] = x.load.interpolate(limit_direction="both")
    quality[r]["load_hours_repaired"] = int(bad[(x.index >= "2019-01-01") & (x.index < "2026-01-01")].sum())
    quality[r]["ba_hours_repaired_all_regions"] = BA_REPAIRED
    x.to_parquet(f"{OUT}/{r}.parquet")
# Lower 48: capacity-weighted mean of the cleaned regional capacity factors
us = frames[US48]
for k in ["solar", "wind"]:
    w = sum(frames[r][k + "_cap"] for r in REGIONS)
    us[k] = (sum(frames[r][k] * frames[r][k + "_cap"] for r in REGIONS) / w.replace(0, np.nan)).fillna(0)
    quality[US48][k] = dict(kind="capacity-weighted mean of the 13 regions (cleaned)", label="est")
us.to_parquet(f"{OUT}/{US48}.parquet")
import json  # noqa: E402
json.dump(quality, open(f"{OUT}/quality.json", "w"), indent=1)

summary = []
for r, x in frames.items():
    y = x[(x.index >= "2019-01-01") & (x.index < "2026-01-01")]
    yr = y.groupby(y.index.year)
    summary.append(dict(region=r, peak_gw=round(y.load.max() / 1e3, 1), twh_2025=round(y.load[y.index.year == 2025].sum() / 1e6, 1),
                        solar_cf=yr.solar.mean().round(3).tolist(), wind_cf=yr.wind.mean().round(3).tolist(),
                        hydro_twh_2025=round(y.hydro_mw[y.index.year == 2025].sum() / 1e6, 1), net_import_p99_gw=round(np.percentile(-y.interchange, 99) / 1e3, 1),
                        repaired=quality[r]["load_hours_repaired"]))
pd.set_option("display.width", 250)
print(pd.DataFrame(summary).to_string())
print(json.dumps({r: {k: v["kind"] for k, v in q.items() if k in ("solar", "wind")} for r, q in quality.items()}, indent=0))
