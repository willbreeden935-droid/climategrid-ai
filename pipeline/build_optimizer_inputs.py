"""Phase 2: inputs for the live, user-configurable ERCOT optimizer (site/opt.json).

Everything the browser optimizer (site/opt-core.js) and the Python reference (pipeline/opt_core.py) need:
  * 3-hour chronological series for 7 observed weather years (2019-2025): load, solar CF, wind CF   [observed, EIA-930 via PUDL]
  * Winter Storm Uri (10-20 Feb 2021): observed load was curtailed by rotating outages, so those days are
    rescaled to the demand model's estimate of unconstrained demand                                   [estimated, flagged]
  * per-day climate sensitivity of demand: ratio(dT) = 1 + a*dT + b*dT^2, fitted to the demand-model ensemble
    (weather regression + gradient boosting) evaluated at +1 and +3 C                                   [model estimate]
  * CMIP6 monthly warming deltas (NASA NEX-GDDP, 3 models, SSP2-4.5 and SSP5-8.5)                        [model projection]
  * representative days per weather year: k-means medoids + forced extreme days                         [derived]
  * existing ERCOT fleet by target year (EIA-860 announced retirements + 60-year fossil age limit)       [observed + assumption]
  * existing-fleet heat rates (EIA-923 via PUDL, 2024, capacity weighted)                                [observed]
  * new-build costs: NREL ATB 2024 v3 (Market case, 30-yr cost recovery), Conservative/Moderate/Advanced [projection]
Run after demand_model.py, cf_profiles.py and climate_demand.py."""
import json, os, pickle, sys
import numpy as np, pandas as pd
from sklearn.cluster import KMeans
sys.path.insert(0, os.path.dirname(__file__))
D = os.path.expanduser("~/data"); OUT = os.path.expanduser("~/cg/out")
SITE = os.path.join(os.path.dirname(__file__), "..", "site")
STEP = 3; SPD = 24 // STEP                      # 3-hour steps, 8 per day
YEARS = list(range(2019, 2026))
N_CLUSTERS = 12
CPI_2022_TO_2024 = 313.689 / 292.655            # BLS CPI-U annual averages (ATB is in 2022 dollars)

# ---------------- demand model (same ensemble as climate_demand.py) ----------------
exec(open(os.path.join(os.path.dirname(__file__), 'demand_model.py')).read().split("X=feats(df,df.index)")[0])
M = pickle.load(open(f"{D}/models.pkl", 'rb'))['out']
def predict(wx, target='load_mwh', trend=5.5):
    X = feats(wx, wx.index); Xc = X.drop(columns=['trend']); X['trend'] = trend
    return 0.5*np.exp(M[target]['mC'].predict(Xc)) + 0.5*np.exp(M[target]['mB'].predict(X))
w = df[['tmean', 'tmax', 'tmin']].copy()
w = w[(w.index >= '2018-12-01') & (w.index < '2026-01-01')]
def shifted(dt):
    x = w.copy()
    for c in ['tmean', 'tmax', 'tmin']: x[c] = x[c] + dt
    return x
p0 = predict(w); r1 = predict(shifted(1.0))/p0 - 1; r3 = predict(shifted(3.0))/p0 - 1
# fit r(dT) = a dT + b dT^2 through (1, r1) and (3, r3)
b = (r3 - 3*r1) / 6.0; a = r1 - b
sens = pd.DataFrame({'a': a, 'b': b}, index=w.index)
# Uri: estimated unconstrained daily energy (trend at the event date)
uri_days = pd.date_range('2021-02-10', '2021-02-20')
tr = (uri_days - pd.Timestamp('2020-01-01')).days/365.25
uri_pred = pd.Series(0.5*np.exp(M['load_mwh']['mC'].predict(feats(w.loc[uri_days], uri_days).drop(columns=['trend']))) +
                     0.5*np.exp(M['load_mwh']['mB'].predict(feats(w.loc[uri_days], uri_days).assign(trend=tr.values))), index=uri_days)

# ---------------- hourly series ----------------
h = pd.read_parquet(f'{D}/ercot_hourly.parquet').mw
cf = pd.read_parquet(f'{D}/ercot_cf.parquet')
def year_frame(y):
    idx = pd.date_range(f'{y}-01-01 00:00', f'{y}-12-31 23:00', freq='h', tz='US/Central')
    hh = h.copy(); hh.index = hh.index.tz_convert('US/Central')
    c = cf.copy(); c.index = c.index.tz_convert('US/Central')
    x = pd.DataFrame({'load': hh[~hh.index.duplicated()].reindex(idx)}).join(c[~c.index.duplicated()].reindex(idx))
    x = x.interpolate(limit_direction='both')
    x = x.iloc[:365*24]                                    # drop 31 Dec of leap years -> 365 days
    return x
series = {}; uri_note = None
for y in YEARS:
    x = year_frame(y)
    if y == 2021:
        obs = x.load.groupby(x.index.tz_localize(None).normalize()).sum()
        fac = (uri_pred/obs.reindex(uri_days)).clip(lower=1.0)
        dd = x.index.tz_localize(None).normalize()
        x.loc[dd.isin(uri_days), 'load'] = x.load[dd.isin(uri_days)].values*fac.reindex(dd[dd.isin(uri_days)]).values
        uri_note = {'days': [str(d.date()) for d in uri_days], 'scale': [round(float(v), 3) for v in fac.values],
                    'observed_peak_mw': float(h[(h.index >= '2021-02-10') & (h.index < '2021-02-21')].max()),
                    'estimated_peak_mw': float(x.load[dd.isin(uri_days)].max())}
    n = len(x)//STEP
    L = x.load.values[:n*STEP].reshape(n, STEP).mean(1)
    S = x.solar.values[:n*STEP].reshape(n, STEP).mean(1)
    W = x.wind.values[:n*STEP].reshape(n, STEP).mean(1)
    days = pd.date_range(f'{y}-01-01', periods=365)
    sd = sens.reindex(days).ffill().bfill()
    series[y] = dict(load=L, solar=S, wind=W, a=sd.a.values, b=sd.b.values, month=days.month.values,
                     tmin=w.tmin.reindex(days).ffill().values, tmax=w.tmax.reindex(days).ffill().values)

# ---------------- existing fleet by target year ----------------
from capacity_lp import existing_fleet
fleet = {str(Y): {k: round(v, 1) for k, v in existing_fleet(Y).items()} for Y in range(2026, 2061)}
fleet_now = existing_fleet(2026)

# ---------------- representative days ----------------
def rep_days(y):
    s = series[y]; L = s['load'].reshape(365, SPD); So = s['solar'].reshape(365, SPD); Wi = s['wind'].reshape(365, SPD)
    net = L - fleet_now['solar']*So - fleet_now['wind']*Wi
    forced = {}
    forced['highest demand'] = int(L.max(1).argmax())
    forced['highest demand after solar and wind'] = int(net.max(1).argmax())
    top = np.argsort(L.max(1))[-30:]
    forced['least wind on a high-demand day'] = int(top[Wi[top].mean(1).argmin()])
    forced['coldest day'] = int(np.argmin(s['tmin']))
    forced['hottest day'] = int(np.argmax(s['tmax']))
    fd = sorted(set(forced.values()))
    rest = np.array([d for d in range(365) if d not in fd])
    feat = np.hstack([L[rest]/L.mean(), So[rest], Wi[rest]])
    km = KMeans(n_clusters=N_CLUSTERS, n_init=20, random_state=0).fit(feat)
    reps = []
    for k in range(N_CLUSTERS):
        m = np.where(km.labels_ == k)[0]
        dist = ((feat[m] - km.cluster_centers_[k])**2).sum(1)
        reps.append([int(rest[m[dist.argmin()]]), int(len(m)), 'typical'])
    for lab, d in forced.items():
        if d in [r[0] for r in reps if r[2] != 'typical']: continue
        reps.append([d, 1, lab])
    reps.sort()
    assert sum(r[1] for r in reps) == 365
    return [{'day': r[0], 'weight': r[1], 'kind': r[2], 'date': str((pd.Timestamp(f'{y}-01-01') + pd.Timedelta(days=r[0])).date())} for r in reps]

# ---------------- costs: NREL ATB 2024 ----------------
a = pd.read_csv(f'{D}/ATBe_2024.csv', low_memory=False)
a = a[(a.core_metric_case == 'Market') & (a.crpyears == 30)]
def atb(tech, detail, param, scen):
    x = a[(a.technology == tech) & (a.techdetail == detail) & (a.core_metric_parameter == param) & (a.scenario == scen)]
    x = x.groupby('core_metric_variable').value.first()
    return {int(k): float(v)*(CPI_2022_TO_2024 if param in ('CAPEX', 'Fixed O&M', 'Variable O&M') else 1.0) for k, v in x.items() if 2025 <= int(k) <= 2050}
cost = {}
for scen in ['Conservative', 'Moderate', 'Advanced']:
    c = {}
    for key, tech, det in [('solar', 'UtilityPV', 'Class5'), ('wind', 'LandbasedWind', 'Class4'),
                           ('CCGT', 'NaturalGas_FE', 'NG 2-on-1 Combined Cycle (H-Frame)'), ('OCGT', 'NaturalGas_FE', 'NG Combustion Turbine (F-Frame)'),
                           ('nuclear', 'Nuclear', 'Nuclear - Large')]:
        c[key] = {'capex_kw': atb(tech, det, 'CAPEX', scen), 'fom_kw_yr': atb(tech, det, 'Fixed O&M', scen)}
        if key in ('CCGT', 'OCGT', 'nuclear'):
            c[key]['vom_mwh'] = atb(tech, det, 'Variable O&M', scen); c[key]['heat_rate'] = atb(tech, det, 'Heat Rate', scen)
    c['nuclear']['fuel_mwh'] = atb('Nuclear', 'Nuclear - Large', 'Fuel', scen)
    # battery: ATB gives $/kW for 2,4,6,8,10-hour systems; split into power ($/kW) and energy ($/kWh) by a linear fit
    caps = {hrs: atb('Utility-Scale Battery Storage', f'{hrs}Hr Battery Storage', 'CAPEX', scen) for hrs in [2, 4, 6, 8, 10]}
    foms = {hrs: atb('Utility-Scale Battery Storage', f'{hrs}Hr Battery Storage', 'Fixed O&M', scen) for hrs in [2, 4, 6, 8, 10]}
    P = {}; E = {}; Pf = {}; Ef = {}
    for yr in caps[4]:
        hrs = np.array([2, 4, 6, 8, 10]); v = np.array([caps[hh][yr] for hh in hrs]); fv = np.array([foms[hh][yr] for hh in hrs])
        e, p = np.polyfit(hrs, v, 1); ef, pf = np.polyfit(hrs, fv, 1)
        P[yr], E[yr], Pf[yr], Ef[yr] = p, e, pf, ef
    c['bat_P'] = {'capex_kw': P, 'fom_kw_yr': Pf}; c['bat_E'] = {'capex_kwh': E, 'fom_kwh_yr': Ef}
    cost[scen] = c
def rnd(o, nd=3):
    if isinstance(o, dict): return {str(k): rnd(v, nd) for k, v in o.items()}
    if isinstance(o, (list, tuple)): return [rnd(v, nd) for v in o]
    if isinstance(o, (float, np.floating)): return round(float(o), nd)
    if isinstance(o, np.integer): return int(o)
    return o

cl = json.load(open(f"{OUT}/climate.json"))
dT = {s: np.mean([v for v in cl['deltas_c'][s].values()], axis=0).round(3).tolist() for s in cl['deltas_c']}

out = dict(
    version='opt-1', step_hours=STEP, steps_per_day=SPD, years=YEARS,
    series={str(y): {'load': np.round(s['load']).astype(int).tolist(), 'solar': np.round(s['solar']*1000).astype(int).tolist(),
                     'wind': np.round(s['wind']*1000).astype(int).tolist(), 'sa': np.round(s['a']*1e5).astype(int).tolist(),
                     'sb': np.round(s['b']*1e5).astype(int).tolist(), 'month': s['month'].tolist()} for y, s in series.items()},
    series_scale={'load': 'MW', 'solar': 'capacity factor x1000', 'wind': 'capacity factor x1000', 'sa': 'x1e-5 per C', 'sb': 'x1e-5 per C^2'},
    rep_days={str(y): rep_days(y) for y in YEARS},
    level_to_2025={str(y): round(float(np.exp(M['load_mwh']['tcoef']*(2025-y))), 4) for y in YEARS},
    uri=uri_note,
    cmip6_dT_month={'ssp245': dT['ssp245'], 'ssp585': dT['ssp585'], 'models': cl['models'],
                    'note': 'ensemble-mean monthly warming 2045-2054 vs 2005-2014; scaled by (year-2020)/40'},
    fleet=fleet,
    existing_heat_rate={'CCGT': 7.33, 'OCGT': 10.5, 'gas_steam': 12.04, 'coal': 10.95,
                        'source': 'EIA-923 via PUDL 2024 capacity-weighted unit heat rates (CA/CT, ST, coal); peakers not reported, 10.5 is an assumption'},
    cost=rnd(cost), cost_dollar_year=2024,
    defaults=dict(gas_usd_mmbtu=3.15, coal_usd_mmbtu=1.93, existing_fom={'coal': 45.0, 'gas': 20.0}),
    lca_g_kwh={'solar': 48, 'wind': 11, 'nuclear': 12, 'gas_upstream_g_per_kwh_th': 0.0},
)
os.makedirs(SITE, exist_ok=True)
json.dump(out, open(os.path.join(SITE, 'opt.json'), 'w'), separators=(',', ':'))
print('opt.json bytes', os.path.getsize(os.path.join(SITE, 'opt.json')))
print('uri', uri_note)
print('rep days 2025', out['rep_days']['2025'])
# check the linearised climate ratio against the full model for 2025 / SSP2-4.5 / 2050
chk = pd.read_csv(f"{D}/climate_ratio_ssp245_2050.csv", index_col=0, parse_dates=True).r.reindex(pd.date_range("2025-01-01", periods=365))
dm = np.array(dT['ssp245'])*(2050-2020)/40
s = series[2025]; dd = dm[s['month']-1]; approx = 1 + s['a']*dd + s['b']*dd**2
ok = ~np.isnan(chk.values); print("ratio check: mean abs diff", float(np.mean(np.abs(approx[ok] - chk.values[ok]))))
