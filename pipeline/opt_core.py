"""Python reference implementation of the ClimateGrid regional capacity-expansion / dispatch LP.

Written separately from the browser model (site/opt-core.js) from the same specification (docs/RESEARCH_METHODOLOGY.md, section 3),
so the two can check each other: tests/test_reproducibility.py solves identical inputs with both and compares
objective value, new builds and unserved energy. Solver: HiGHS through scipy.optimize.linprog(method='highs').

Usage:  python pipeline/opt_core.py '{"region": "MIDA", "target_year": 2050}'
"""
import json, os, sys, time
import numpy as np, scipy.sparse as sp
from scipy.optimize import linprog

HERE = os.path.dirname(os.path.abspath(__file__))
STEP, SPD = 3, 8
GEN = ['s', 'wi', 'ccO', 'ccN', 'gtO', 'gtN', 'nu', 'co', 'st', 'hy', 'im', 'ch', 'dis', 'soc', 'drd', 'dru', 'dc', 'u']
BUILD = ['solar', 'wind', 'CCGT', 'OCGT', 'nuclear', 'batP', 'batE', 'DR', 'EE']
LIFE = dict(solar=30, wind=30, CCGT=30, OCGT=30, nuclear=60, bat=15)
EF_GAS, EF_COAL, EF_GAS_UP = 0.05306, 0.0972, 0.0253          # t CO2e / MMBtu
LCA = dict(solar=0.048, wind=0.011, nuclear=0.012, hydro=0.024)              # t CO2e / MWh
BAT_EMB = 90.0                                                  # t CO2e per MWh of battery energy capacity
RTE, AV_TH, AV_NU = 0.85, 0.95, 0.92
DEFAULTS = dict(mode='plan', target_year=2035, weather_year=2025, climate='ssp245', extra_dT=0.0, growth=0.02,
                large_load_gw=0.0, dc_flex_share=0.0, dc_flex_hours=4.0, dc_curtail_cost=300.0,
                cost_scenario='Moderate', gas_price=3.15, coal_price=1.93, carbon_price=0.0, carbon_basis='direct',
                discount=0.07, voll=10000.0, reserve_margin=0.15, use_reserve=True,
                allow=dict(solar=True, wind=True, CCGT=True, OCGT=True, nuclear=True, battery=True, vpp=True, ee=True, imports=True),
                import_price=60.0, import_ef=0.37, import_share=1.0,
                nuclear_earliest=2035, vpp_max_share=0.10, vpp_hours=4.0, vpp_rebound=0.10, vpp_availability=0.85,
                vpp_cost_kw_yr=45.0, ee_max=0.15, ee_cost_mwh=50.0, pv_temp_coeff=0.004, thermal_derate_per_c=0.007,
                thermal_outage=0.0, wind_mult=1.0, solar_mult=1.0, days=None, fixed_build=None)


REGIONS = ['CAL', 'CAR', 'CENT', 'FLA', 'MIDA', 'MIDW', 'NE', 'NY', 'NW', 'SE', 'SW', 'TEN', 'TEX', 'US48']


def load_data(region='TEX'):
    return json.load(open(os.path.join(HERE, '..', 'site', 'regions', f'{region}.json')))


def regional_defaults(data):
    """the page's default fuel prices for a region (EIA-923 2025 delivered cost)"""
    return dict(gas_price=data['defaults']['gas_usd_mmbtu'], coal_price=data['defaults']['coal_usd_mmbtu'])


def crf(r, n):
    return 1 / n if r == 0 else r / (1 - (1 + r) ** -n)


def interp_year(tab, y):
    ks = sorted(int(k) for k in tab)
    return float(np.interp(y, ks, [tab[str(k)] for k in ks]))


def params(p):
    q = json.loads(json.dumps(DEFAULTS))
    for k, v in (p or {}).items():
        if k == 'allow': q['allow'].update(v)
        else: q[k] = v
    return q


def economics(data, p):
    c, y, r = data['cost'][p['cost_scenario']], min(max(p['target_year'], 2025), 2050), p['discount']
    iy = lambda tab: interp_year(tab, y)
    ann = lambda capex, fom, life: (capex * crf(r, life) + fom) * 1000
    T = {}
    for k in ['solar', 'wind', 'CCGT', 'OCGT', 'nuclear']:
        T[k] = dict(fixed=ann(iy(c[k]['capex_kw']), iy(c[k]['fom_kw_yr']), LIFE[k]), capex=iy(c[k]['capex_kw']) * 1000)
    for k in ['CCGT', 'OCGT']:
        T[k]['hr'] = iy(c[k]['heat_rate']); T[k]['vom'] = iy(c[k]['vom_mwh'])
    T['nuclear']['vom'] = iy(c['nuclear']['vom_mwh']) + iy(c['nuclear']['fuel_mwh'])
    T['batP'] = dict(fixed=ann(iy(c['bat_P']['capex_kw']), iy(c['bat_P']['fom_kw_yr']), LIFE['bat']), capex=iy(c['bat_P']['capex_kw']) * 1000)
    T['batE'] = dict(fixed=ann(iy(c['bat_E']['capex_kwh']), iy(c['bat_E']['fom_kwh_yr']), LIFE['bat']), capex=iy(c['bat_E']['capex_kwh']) * 1000)
    g, hr = p['gas_price'], data['existing_heat_rate']
    gas = lambda h: (EF_GAS * h, (EF_GAS + EF_GAS_UP) * h)
    V = {'s': (0, 0, LCA['solar']), 'wi': (0, 0, LCA['wind']),
         'ccO': (2.0 + g * hr['CCGT'], *gas(hr['CCGT'])), 'ccN': (T['CCGT']['vom'] + g * T['CCGT']['hr'], *gas(T['CCGT']['hr'])),
         'gtO': (7.0 + g * hr['OCGT'], *gas(hr['OCGT'])), 'gtN': (T['OCGT']['vom'] + g * T['OCGT']['hr'], *gas(T['OCGT']['hr'])),
         'nu': (T['nuclear']['vom'], 0, LCA['nuclear']), 'co': (4.5 + p['coal_price'] * hr['coal'], EF_COAL * hr['coal'], EF_COAL * hr['coal']),
         'st': (4.0 + g * hr['gas_steam'], *gas(hr['gas_steam'])),
         'hy': (0, 0, LCA['hydro']), 'im': (p['import_price'], p['import_ef'], p['import_ef']), 'ch': (0, 0, 0), 'dis': (0.5, 0, 0), 'soc': (0, 0, 0),
         'drd': (0, 0, 0), 'dru': (0, 0, 0), 'dc': (p['dc_curtail_cost'], 0, 0), 'u': (p['voll'], 0, 0)}
    return T, V


def inputs(data, p):
    S = data['series'][str(p['weather_year'])]
    if p['mode'] == 'plan':
        R = data['rep_days'][str(p['weather_year'])]
        days = np.array([r['day'] for r in R]); wts = np.array([r['weight'] for r in R], float); chrono = False
    else:
        a, b = (0, 364) if p['mode'] == 'full' or p['days'] is None else p['days']
        days = np.arange(a, b + 1); wts = np.ones(len(days)); chrono = True
    lvl = data['level_to_2025'][str(p['weather_year'])] * (1 + p['growth']) ** (p['target_year'] - 2025)
    dTm = np.zeros(12) if p['climate'] == 'none' else np.array(data['cmip6_dT_month'][p['climate']]) * (p['target_year'] - 2020) / 40
    load = np.array(S['load'], float); base = np.sort(load)[int(len(load) * 0.1)] * lvl
    month = np.array(S['month']); sa = np.array(S['sa']) * 1e-5; sb = np.array(S['sb']) * 1e-5
    dt_day = dTm[month[days] - 1] + p['extra_dT']
    ratio = 1 + sa[days] * dt_day + sb[days] * dt_day ** 2
    src = (days[:, None] * SPD + np.arange(SPD)[None, :]).ravel()
    rep = lambda v: np.repeat(v, SPD)
    Lb = load[src] * lvl * rep(ratio)
    L = Lb + p['large_load_gw'] * 1000
    WS = np.maximum(Lb - base, 0)
    dpos = np.maximum(rep(dt_day), 0)
    cfS = np.maximum(0, np.array(S['solar'])[src] / 1000 * p['solar_mult'] * (1 - p['pv_temp_coeff'] * dpos))
    cfW = np.minimum(1, np.array(S['wind'])[src] / 1000 * p['wind_mult'])
    avTh = AV_TH * (1 - p['thermal_derate_per_c'] * dpos) * (1 - p['thermal_outage'])
    F = data['fleet'][str(min(max(p['target_year'], 2026), 2060))]
    OT = np.array(S['other'], float)[src] if 'other' in S else np.zeros(len(src))
    HY = np.array(S['hydro'], float)[src] if 'hydro' in S else np.zeros(len(src))
    return dict(days=days, w=rep(wts), wts=wts, n=len(src), L=L, OT=OT, HY=HY, WS=WS, cfS=cfS, cfW=cfW, avTh=avTh, F=F, chrono=chrono)


def solve(data, pin):
    p = params(pin); I = inputs(data, p); T, V = economics(data, p)
    n, L, WS, cfS, cfW, avTh, w, F, OT, HY = (I[k] for k in ['n', 'L', 'WS', 'cfS', 'cfW', 'avTh', 'w', 'F', 'OT', 'HY'])
    NB, K = len(BUILD), len(GEN)
    nv = NB + n * K
    b = {k: i for i, k in enumerate(BUILD)}
    x = lambda v: NB + np.arange(n) * K + GEN.index(v)           # column indices of dispatch variable v for all steps
    c = np.zeros(nv); lo = np.zeros(nv); up = np.full(nv, np.inf)
    for k in ['solar', 'wind', 'CCGT', 'OCGT', 'nuclear', 'batP']: c[b[k]] = T[k]['fixed']
    c[b['batE']] = T['batE']['fixed'] + (p['carbon_price'] * BAT_EMB / LIFE['bat'] if p['carbon_basis'] == 'lifecycle' else 0)
    c[b['DR']] = p['vpp_cost_kw_yr'] * 1000
    c[b['EE']] = p['ee_cost_mwh'] * float((WS * w * STEP).sum())
    al = p['allow']
    for k, a in [('solar', 'solar'), ('wind', 'wind'), ('CCGT', 'CCGT'), ('OCGT', 'OCGT')]:
        if not al[a]: up[b[k]] = 0
    if not al['nuclear'] or p['target_year'] < p['nuclear_earliest']: up[b['nuclear']] = 0
    if not al['battery']: up[b['batP']] = up[b['batE']] = 0
    up[b['DR']] = p['vpp_max_share'] * L.max() if al['vpp'] else 0
    up[b['EE']] = p['ee_max'] if al['ee'] else 0
    if p['mode'] == 'dispatch' or p['fixed_build']:
        for k in BUILD: lo[b[k]] = up[b[k]] = (p['fixed_build'] or {}).get(k, 0.0)
    ei = 2 if p['carbon_basis'] == 'lifecycle' else 1
    for v in GEN: c[x(v)] = w * STEP * (V[v][0] + p['carbon_price'] * V[v][ei])
    up[x('ccO')] = F['CCGT'] * avTh; up[x('gtO')] = F['OCGT'] * avTh; up[x('co')] = F['coal'] * avTh; up[x('st')] = F['gas_steam'] * avTh
    up[x('dc')] = p['large_load_gw'] * 1000 * p['dc_flex_share']
    up[x('hy')] = F.get('hydro', 0.0)
    up[x('im')] = data.get('import_cap_mw', 0.0) * p['import_share'] if al['imports'] else 0.0

    Aub, bub, Aeq, beq = [], [], [], []           # lists of (rows, cols, vals) blocks
    t = np.arange(n); one = np.ones(n)
    def block(store, rhs, entries, b_):
        r0 = sum(len(r) for r in rhs); rows, cols, vals = [], [], []
        for cidx, coef in entries:
            cidx = np.broadcast_to(cidx, (len(b_),)); coef = np.broadcast_to(coef, (len(b_),))
            rows.append(r0 + np.arange(len(b_))); cols.append(cidx); vals.append(coef)
        store.append((np.concatenate(rows), np.concatenate(cols), np.concatenate(vals))); rhs.append(np.asarray(b_, float))
    BN = lambda k: np.full(n, b[k])
    # energy balance
    block(Aeq, beq, [(x(v), one) for v in ['s', 'wi', 'ccO', 'ccN', 'gtO', 'gtN', 'nu', 'co', 'st', 'hy', 'im', 'dis', 'drd', 'dc', 'u']] +
          [(x('ch'), -one), (x('dru'), -one), (BN('EE'), WS)], L - OT)
    block(Aub, bub, [(x('s'), one), (BN('solar'), -cfS)], F['solar'] * cfS)
    block(Aub, bub, [(x('wi'), one), (BN('wind'), -cfW)], F['wind'] * cfW)
    block(Aub, bub, [(x('ccN'), one), (BN('CCGT'), -avTh)], np.zeros(n))
    block(Aub, bub, [(x('gtN'), one), (BN('OCGT'), -avTh)], np.zeros(n))
    av_nu = AV_NU * (1 - p['thermal_outage'])
    block(Aub, bub, [(x('nu'), one), (BN('nuclear'), -av_nu * one)], F['nuclear'] * av_nu * one)
    block(Aub, bub, [(x('ch'), one), (BN('batP'), -one)], F['bat_P'] * one)
    block(Aub, bub, [(x('dis'), one), (BN('batP'), -one)], F['bat_P'] * one)
    block(Aub, bub, [(x('soc'), one), (BN('batE'), -one)], F['bat_E'] * one)
    block(Aub, bub, [(x('drd'), one), (BN('DR'), -p['vpp_availability'] * one)], np.zeros(n))
    block(Aub, bub, [(x('dru'), one), (BN('DR'), -one)], np.zeros(n))
    # storage: cyclic within each representative day, or over the whole chronological run
    if I['chrono']: prev = np.roll(t, 1)
    else: prev = (t // SPD) * SPD + (t % SPD - 1) % SPD
    ec = np.sqrt(RTE)
    block(Aeq, beq, [(x('soc'), one), (x('soc')[prev], -one), (x('ch'), -ec * STEP * one), (x('dis'), STEP / ec * one)], np.zeros(n))
    # daily rules for flexible demand and data-centre curtailment
    nd = n // SPD
    dd = np.arange(nd)
    rowsE = [(x('dru')[dd * SPD + h], np.ones(nd)) for h in range(SPD)] + [(x('drd')[dd * SPD + h], -(1 + p['vpp_rebound']) * np.ones(nd)) for h in range(SPD)]
    block(Aeq, beq, rowsE, np.zeros(nd))
    block(Aub, bub, [(x('drd')[dd * SPD + h], STEP * np.ones(nd)) for h in range(SPD)] + [(np.full(nd, b['DR']), -p['vpp_hours'] * np.ones(nd))], np.zeros(nd))
    block(Aub, bub, [(x('dc')[dd * SPD + h], STEP * np.ones(nd)) for h in range(SPD)],
          np.full(nd, p['dc_flex_hours'] * p['large_load_gw'] * 1000 * p['dc_flex_share']))
    block(Aub, bub, [(x('hy')[dd * SPD + h], np.ones(nd)) for h in range(SPD)], HY.reshape(nd, SPD).sum(1))   # hydro within the day's observed energy
    # battery duration 1-8 h for new builds
    block(Aub, bub, [(np.array([b['batP']]), np.array([1.0])), (np.array([b['batE']]), np.array([-1.0]))], [0.0])
    block(Aub, bub, [(np.array([b['batE']]), np.array([1.0])), (np.array([b['batP']]), np.array([-8.0]))], [0.0])
    # planning reserve: firm capacity >= (1+RM)(L - EE*WS) on the highest-load and highest-net-load steps
    if p['use_reserve'] and p['mode'] != 'dispatch':
        net = L - F['solar'] * cfS - F['wind'] * cfW
        k = 12 if p['mode'] == 'plan' else 60
        top = np.array(sorted(set(np.argsort(-L, kind='stable')[:k]) | set(np.argsort(-net, kind='stable')[:k])))
        rm = 1 + p['reserve_margin']
        firm = ((F['CCGT'] + F['OCGT'] + F['coal'] + F['gas_steam']) * avTh[top] + F['nuclear'] * av_nu + F['solar'] * cfS[top] + F['wind'] * cfW[top]
                + 0.25 * F['bat_E'] + HY[top] + OT[top] + p['large_load_gw'] * 1000 * p['dc_flex_share'])
        m = len(top); full = lambda k_: np.full(m, b[k_])
        # written as  -(firm new) <= firm_existing - rm*L
        block(Aub, bub, [(full('CCGT'), -avTh[top]), (full('OCGT'), -avTh[top]), (full('nuclear'), -av_nu * np.ones(m)), (full('solar'), -cfS[top]),
                         (full('wind'), -cfW[top]), (full('batE'), -0.25 * np.ones(m)), (full('DR'), -p['vpp_availability'] * np.ones(m)),
                         (full('EE'), -rm * WS[top])], firm - rm * L[top])
    def assemble(store, rhs):
        r = np.concatenate([s[0] for s in store]); cc = np.concatenate([s[1] for s in store]); v = np.concatenate([s[2] for s in store])
        bb = np.concatenate(rhs); keep = v != 0
        return sp.csr_matrix((v[keep], (r[keep], cc[keep])), shape=(len(bb), nv)), bb
    A1, b1 = assemble(Aub, bub); A2, b2 = assemble(Aeq, beq)
    t0 = time.time()
    res = linprog(c, A_ub=A1, b_ub=b1, A_eq=A2, b_eq=b2, bounds=np.c_[lo, up], method='highs')
    if res.status != 0: return dict(status=res.message)
    X = res.x
    N = {k: float(X[b[k]]) for k in BUILD}
    G = {v: X[x(v)] for v in GEN}
    scale = 1.0 if p['mode'] == 'dispatch' else 365 / I['wts'].sum()
    ww = w * STEP
    ue = float((G['u'] * ww).sum())
    capex = sum(N[k] * T[k]['capex'] for k in ['solar', 'wind', 'CCGT', 'OCGT', 'nuclear', 'batP', 'batE'])
    return dict(status='optimal', solve_s=round(time.time() - t0, 2), objective_busd=res.fun / 1e9, build=N, capex_busd=capex / 1e9,
                unserved_gwh=ue * scale / 1000, peak_gw=float(L.max() / 1000), energy_twh=float((L * ww).sum() * scale / 1e6),
                rows=A1.shape[0] + A2.shape[0], cols=nv,
                gen_twh={v: float((G[v] * ww).sum() * scale / 1e6) for v in ['s', 'wi', 'ccO', 'ccN', 'gtO', 'gtN', 'nu', 'co', 'st', 'hy', 'im', 'dis']})


if __name__ == '__main__':
    q = json.loads(sys.argv[1] if len(sys.argv) > 1 else '{}')
    d = load_data(q.get('region', 'TEX'))
    print(json.dumps(solve(d, dict(regional_defaults(d), **q)), indent=1))
