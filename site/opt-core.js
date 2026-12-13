/* ClimateGrid AI: regional capacity-expansion and dispatch linear program.
 * One formulation, used three ways:
 *   mode "plan"     : choose new builds + dispatch on representative days (k-means medoids + forced extreme days), weighted to a year
 *   mode "full"     : choose new builds + dispatch on all 365 days, chronological (validation run)
 *   mode "dispatch" : builds fixed (lb = ub), dispatch over a chosen run of days (stress tests, reliability checks)
 * The same model is written independently in Python (pipeline/opt_core.py) and both are compared in tests/.
 * Units: MW, MWh, US$ (2024), tonnes CO2e. Time step: 3 hours. Runs in a browser Web Worker or in Node. */
(function (root) {
  'use strict';
  const STEP = 3, SPD = 8;
  const GEN = ['s', 'wi', 'ccO', 'ccN', 'gtO', 'gtN', 'nu', 'co', 'st', 'hy', 'im', 'ch', 'dis', 'soc', 'drd', 'dru', 'dc', 'u'];
  const K = GEN.length;
  const BUILD = ['solar', 'wind', 'CCGT', 'OCGT', 'nuclear', 'batP', 'batE', 'DR', 'EE'];
  const NB = BUILD.length;
  const LIFE = { solar: 30, wind: 30, CCGT: 30, OCGT: 30, nuclear: 60, bat: 15 };
  const EF = { gas: 0.05306, coal: 0.0972, gas_up: 0.0253 };          // t CO2e per MMBtu: EPA 40 CFR 98 Table C-1; gas upstream derived from IPCC AR5
  const LCA = { solar: 0.048, wind: 0.011, nuclear: 0.012, hydro: 0.024 };  // t CO2e per MWh, IPCC AR5 WGIII Annex III medians
  const BAT_EMB_T_PER_MWH = 90;                                        // Kallitsis et al. 2024 midpoint (60-120 kg/kWh)
  const RTE = 0.85, AV_TH = 0.95, AV_NU = 0.92;

  const DEFAULTS = {
    mode: 'plan', target_year: 2035, weather_year: 2025, climate: 'ssp245', extra_dT: 0,
    growth: 0.02, large_load_gw: 0, dc_flex_share: 0, dc_flex_hours: 4, dc_curtail_cost: 300,
    cost_scenario: 'Moderate', gas_price: 3.15, coal_price: 1.93, carbon_price: 0, carbon_basis: 'direct',
    discount: 0.07, voll: 10000, reserve_margin: 0.15, use_reserve: true,
    allow: { solar: true, wind: true, CCGT: true, OCGT: true, nuclear: true, battery: true, vpp: true, ee: true, imports: true },
    import_price: 60, import_ef: 0.37, import_share: 1,   // imports: $/MWh and t CO2e/MWh are assumptions; cap = observed 99th-percentile net import x share
    nuclear_earliest: 2035,
    vpp_max_share: 0.10, vpp_hours: 4, vpp_rebound: 0.10, vpp_availability: 0.85, vpp_cost_kw_yr: 45,
    ee_max: 0.15, ee_cost_mwh: 50,
    pv_temp_coeff: 0.004, thermal_derate_per_c: 0.007, thermal_outage: 0, wind_mult: 1, solar_mult: 1,
    days: null,                 // dispatch mode: [first, last] day index within the weather year (inclusive)
    fixed_build: null,          // dispatch mode: {solar: MW, ...}
  };

  const crf = (r, n) => r === 0 ? 1 / n : r / (1 - Math.pow(1 + r, -n));
  function interpYear(tab, y) {                      // tab: {"2025": v, ...}
    const ks = Object.keys(tab).map(Number).sort((a, b) => a - b);
    if (y <= ks[0]) return tab[ks[0]]; if (y >= ks[ks.length - 1]) return tab[ks[ks.length - 1]];
    for (let i = 1; i < ks.length; i++) if (y <= ks[i]) { const a = ks[i - 1], b = ks[i]; return tab[a] + (tab[b] - tab[a]) * (y - a) / (b - a); }
  }
  function merge(p) { const o = JSON.parse(JSON.stringify(DEFAULTS)); for (const k in p) { if (k === 'allow') Object.assign(o.allow, p.allow); else o[k] = p[k]; } return o; }

  // ---------- technology economics ----------
  function techs(data, p) {
    const c = data.cost[p.cost_scenario], y = Math.min(Math.max(p.target_year, 2025), 2050), r = p.discount;
    const ann = (capex_kw, fom_kw, life) => (capex_kw * crf(r, life) + fom_kw) * 1000;  // $/MW-yr
    const g = p.gas_price, hr = data.existing_heat_rate;
    const T = {
      solar: { fixed: ann(interpYear(c.solar.capex_kw, y), interpYear(c.solar.fom_kw_yr, y), LIFE.solar), capex: interpYear(c.solar.capex_kw, y) * 1000 },
      wind: { fixed: ann(interpYear(c.wind.capex_kw, y), interpYear(c.wind.fom_kw_yr, y), LIFE.wind), capex: interpYear(c.wind.capex_kw, y) * 1000 },
      CCGT: { fixed: ann(interpYear(c.CCGT.capex_kw, y), interpYear(c.CCGT.fom_kw_yr, y), LIFE.CCGT), capex: interpYear(c.CCGT.capex_kw, y) * 1000, hr: interpYear(c.CCGT.heat_rate, y), vom: interpYear(c.CCGT.vom_mwh, y) },
      OCGT: { fixed: ann(interpYear(c.OCGT.capex_kw, y), interpYear(c.OCGT.fom_kw_yr, y), LIFE.OCGT), capex: interpYear(c.OCGT.capex_kw, y) * 1000, hr: interpYear(c.OCGT.heat_rate, y), vom: interpYear(c.OCGT.vom_mwh, y) },
      nuclear: { fixed: ann(interpYear(c.nuclear.capex_kw, y), interpYear(c.nuclear.fom_kw_yr, y), LIFE.nuclear), capex: interpYear(c.nuclear.capex_kw, y) * 1000, vom: interpYear(c.nuclear.vom_mwh, y) + interpYear(c.nuclear.fuel_mwh, y) },
      batP: { fixed: ann(interpYear(c.bat_P.capex_kw, y), interpYear(c.bat_P.fom_kw_yr, y), LIFE.bat), capex: interpYear(c.bat_P.capex_kw, y) * 1000 },
      batE: { fixed: ann(interpYear(c.bat_E.capex_kwh, y), interpYear(c.bat_E.fom_kwh_yr, y), LIFE.bat), capex: interpYear(c.bat_E.capex_kwh, y) * 1000 },
    };
    // variable cost $/MWh and emissions t/MWh for each dispatch variable
    const V = {
      s: { c: 0, d: 0, l: LCA.solar }, wi: { c: 0, d: 0, l: LCA.wind },
      ccO: { c: 2.0 + g * hr.CCGT, d: EF.gas * hr.CCGT, l: (EF.gas + EF.gas_up) * hr.CCGT },
      ccN: { c: T.CCGT.vom + g * T.CCGT.hr, d: EF.gas * T.CCGT.hr, l: (EF.gas + EF.gas_up) * T.CCGT.hr },
      gtO: { c: 7.0 + g * hr.OCGT, d: EF.gas * hr.OCGT, l: (EF.gas + EF.gas_up) * hr.OCGT },
      gtN: { c: T.OCGT.vom + g * T.OCGT.hr, d: EF.gas * T.OCGT.hr, l: (EF.gas + EF.gas_up) * T.OCGT.hr },
      nu: { c: T.nuclear.vom, d: 0, l: LCA.nuclear },
      co: { c: 4.5 + p.coal_price * hr.coal, d: EF.coal * hr.coal, l: EF.coal * hr.coal },
      st: { c: 4.0 + g * hr.gas_steam, d: EF.gas * hr.gas_steam, l: (EF.gas + EF.gas_up) * hr.gas_steam },
      hy: { c: 0, d: 0, l: LCA.hydro }, im: { c: p.import_price, d: p.import_ef, l: p.import_ef },
      ch: { c: 0, d: 0, l: 0 }, dis: { c: 0.5, d: 0, l: 0 }, soc: { c: 0, d: 0, l: 0 },
      drd: { c: 0, d: 0, l: 0 }, dru: { c: 0, d: 0, l: 0 }, dc: { c: p.dc_curtail_cost, d: 0, l: 0 }, u: { c: p.voll, d: 0, l: 0 },
    };
    return { T, V };
  }

  // ---------- inputs for the chosen days ----------
  function inputs(data, p) {
    const ys = String(p.weather_year), S = data.series[ys];
    let dayList, weights, blocks;
    if (p.mode === 'plan') {
      const R = data.rep_days[ys]; dayList = R.map(r => r.day); weights = R.map(r => r.weight); blocks = R.map((r, i) => [i]);
    } else if (p.mode === 'full') {
      dayList = Array.from({ length: 365 }, (_, i) => i); weights = dayList.map(() => 1); blocks = [dayList.map((_, i) => i)];
    } else {
      const [a, b] = p.days || [0, 364]; dayList = []; for (let d = a; d <= b; d++) dayList.push(d); weights = dayList.map(() => 1); blocks = [dayList.map((_, i) => i)];
    }
    const lvl = data.level_to_2025[ys] * Math.pow(1 + p.growth, p.target_year - 2025);
    const dTm = p.climate === 'none' ? new Array(12).fill(0) : data.cmip6_dT_month[p.climate].map(v => v * (p.target_year - 2020) / 40);
    // weather-sensitive load base (10th percentile of the whole weather year, before large loads)
    const allL = S.load.slice().sort((a, b) => a - b); const base = allL[Math.floor(allL.length * 0.1)] * lvl;
    const n = dayList.length * SPD;
    const OT = new Float64Array(n), HY = new Float64Array(n), L = new Float64Array(n), WS = new Float64Array(n), cfS = new Float64Array(n), cfW = new Float64Array(n), avTh = new Float64Array(n), w = new Float64Array(n), dayOf = new Int32Array(n), dT = new Float64Array(n);
    const ll = p.large_load_gw * 1000;
    dayList.forEach((d, i) => {
      const dt = dTm[S.month[d] - 1] + p.extra_dT;
      const ratio = 1 + S.sa[d] * 1e-5 * dt + S.sb[d] * 1e-5 * dt * dt;
      for (let h = 0; h < SPD; h++) {
        const t = i * SPD + h, src = d * SPD + h;
        const lb = S.load[src] * lvl * ratio;
        L[t] = lb + ll; WS[t] = Math.max(lb - base, 0);
        OT[t] = S.other ? S.other[src] : 0; HY[t] = S.hydro ? S.hydro[src] : 0;
        cfS[t] = Math.max(0, S.solar[src] / 1000 * p.solar_mult * (1 - p.pv_temp_coeff * Math.max(dt, 0)));
        cfW[t] = Math.min(1, S.wind[src] / 1000 * p.wind_mult);
        avTh[t] = AV_TH * (1 - p.thermal_derate_per_c * Math.max(dt, 0)) * (1 - p.thermal_outage);
        w[t] = weights[i]; dayOf[t] = i; dT[t] = dt;
      }
    });
    const F = data.fleet[String(Math.min(Math.max(p.target_year, 2026), 2060))];
    return { dayList, weights, blocks, n, L, OT, HY, WS, cfS, cfW, avTh, w, dayOf, dT, F, lvl, base, dTm };
  }

  // ---------- build the LP (CSR) ----------
  function build(data, pin) {
    const p = merge(pin), I = inputs(data, p), { T, V } = techs(data, p);
    const { n, L, OT, HY, WS, cfS, cfW, avTh, w, F } = I;
    const ncol = NB + n * K;
    const cost = new Float64Array(ncol), lo = new Float64Array(ncol), up = new Float64Array(ncol).fill(Infinity);
    const B = k => BUILD.indexOf(k), X = (t, v) => NB + t * K + GEN.indexOf(v);
    const avNu = AV_NU * (1 - p.thermal_outage);
    // build costs ($/yr)
    cost[B('solar')] = T.solar.fixed; cost[B('wind')] = T.wind.fixed; cost[B('CCGT')] = T.CCGT.fixed; cost[B('OCGT')] = T.OCGT.fixed;
    cost[B('nuclear')] = T.nuclear.fixed; cost[B('batP')] = T.batP.fixed; cost[B('batE')] = T.batE.fixed + p.carbon_price * (p.carbon_basis === 'lifecycle' ? BAT_EMB_T_PER_MWH / LIFE.bat : 0);
    cost[B('DR')] = p.vpp_cost_kw_yr * 1000;
    let wsE = 0; for (let t = 0; t < n; t++) wsE += WS[t] * w[t] * STEP;
    cost[B('EE')] = p.ee_cost_mwh * wsE;
    const peak = L.reduce((a, b) => Math.max(a, b), 0);
    const A = p.allow;
    if (!A.solar) up[B('solar')] = 0; if (!A.wind) up[B('wind')] = 0; if (!A.CCGT) up[B('CCGT')] = 0; if (!A.OCGT) up[B('OCGT')] = 0;
    if (!A.nuclear || p.target_year < p.nuclear_earliest) up[B('nuclear')] = 0;
    if (!A.battery) { up[B('batP')] = 0; up[B('batE')] = 0; }
    up[B('DR')] = A.vpp ? p.vpp_max_share * peak : 0; up[B('EE')] = A.ee ? p.ee_max : 0;
    if (p.mode === 'dispatch' || p.fixed_build) {
      const fb = p.fixed_build || {};
      for (const k of BUILD) { const v = fb[k] || 0; lo[B(k)] = v; up[B(k)] = v; }
    }
    // dispatch variable costs, weights and bounds
    const em = p.carbon_basis === 'lifecycle' ? 'l' : 'd';
    for (let t = 0; t < n; t++) {
      for (const v of GEN) cost[X(t, v)] = w[t] * STEP * (V[v].c + p.carbon_price * V[v][em]);
      up[X(t, 'ccO')] = F.CCGT * avTh[t]; up[X(t, 'gtO')] = F.OCGT * avTh[t];
      up[X(t, 'co')] = F.coal * avTh[t]; up[X(t, 'st')] = F.gas_steam * avTh[t];
      up[X(t, 'dc')] = p.large_load_gw * 1000 * p.dc_flex_share;
      up[X(t, 'hy')] = F.hydro || 0;
      up[X(t, 'im')] = A.imports ? (data.import_cap_mw || 0) * p.import_share : 0;
    }
    // rows (CSR)
    const starts = [0], idx = [], val = [], rlo = [], rup = [], rname = [];
    const row = (ent, a, b, nm) => { for (const [j, v] of ent) { if (v !== 0) { idx.push(j); val.push(v); } } starts.push(idx.length); rlo.push(a); rup.push(b); rname.push(nm); };
    const eC = Math.sqrt(RTE), dW = STEP;
    const balRow = [];
    for (let t = 0; t < n; t++) {
      balRow.push(rlo.length);
      row([[X(t, 's'), 1], [X(t, 'wi'), 1], [X(t, 'ccO'), 1], [X(t, 'ccN'), 1], [X(t, 'gtO'), 1], [X(t, 'gtN'), 1], [X(t, 'nu'), 1], [X(t, 'co'), 1], [X(t, 'st'), 1],
        [X(t, 'hy'), 1], [X(t, 'im'), 1], [X(t, 'dis'), 1], [X(t, 'ch'), -1], [X(t, 'drd'), 1], [X(t, 'dru'), -1], [X(t, 'dc'), 1], [X(t, 'u'), 1], [B('EE'), WS[t]]], L[t] - OT[t], L[t] - OT[t], 'bal');
      row([[X(t, 's'), 1], [B('solar'), -cfS[t]]], -Infinity, F.solar * cfS[t], 'solar');
      row([[X(t, 'wi'), 1], [B('wind'), -cfW[t]]], -Infinity, F.wind * cfW[t], 'wind');
      row([[X(t, 'ccN'), 1], [B('CCGT'), -avTh[t]]], -Infinity, 0, 'ccN');
      row([[X(t, 'gtN'), 1], [B('OCGT'), -avTh[t]]], -Infinity, 0, 'gtN');
      row([[X(t, 'nu'), 1], [B('nuclear'), -avNu]], -Infinity, F.nuclear * avNu, 'nu');
      row([[X(t, 'ch'), 1], [B('batP'), -1]], -Infinity, F.bat_P, 'chP');
      row([[X(t, 'dis'), 1], [B('batP'), -1]], -Infinity, F.bat_P, 'disP');
      row([[X(t, 'soc'), 1], [B('batE'), -1]], -Infinity, F.bat_E, 'socE');
      row([[X(t, 'drd'), 1], [B('DR'), -p.vpp_availability]], -Infinity, 0, 'drd');
      row([[X(t, 'dru'), 1], [B('DR'), -1]], -Infinity, 0, 'dru');
    }
    // battery state of charge: cyclic within each block (each representative day, or the whole run)
    for (const blk of I.blocks) {
      const ts = []; for (const i of blk) for (let h = 0; h < SPD; h++) ts.push(i * SPD + h);
      ts.forEach((t, k) => { const tp = ts[(k - 1 + ts.length) % ts.length];
        row([[X(t, 'soc'), 1], [X(tp, 'soc'), -1], [X(t, 'ch'), -eC * dW], [X(t, 'dis'), dW / eC]], 0, 0, 'soc'); });
    }
    // per-day flexible demand rules
    const nd = I.dayList.length;
    for (let i = 0; i < nd; i++) {
      const ts = Array.from({ length: SPD }, (_, h) => i * SPD + h);
      row(ts.map(t => [X(t, 'dru'), 1]).concat(ts.map(t => [X(t, 'drd'), -(1 + p.vpp_rebound)])), 0, 0, 'drE');
      row(ts.map(t => [X(t, 'drd'), STEP]).concat([[B('DR'), -p.vpp_hours]]), -Infinity, 0, 'drH');
      row(ts.map(t => [X(t, 'dc'), STEP]), -Infinity, p.dc_flex_hours * p.large_load_gw * 1000 * p.dc_flex_share, 'dcH');
      row(ts.map(t => [X(t, 'hy'), 1]), -Infinity, ts.reduce((a, t) => a + HY[t], 0), 'hyE');   // conventional hydro: within the day's observed energy
    }
    // new batteries: 1 to 8 hours
    row([[B('batP'), 1], [B('batE'), -1]], -Infinity, 0, 'dur1');
    row([[B('batE'), 1], [B('batP'), -8]], -Infinity, 0, 'dur8');
    // planning reserve on the tightest steps (plan and full modes)
    let resSteps = [];
    if (p.use_reserve && p.mode !== 'dispatch') {
      const ord = a => Array.from(a.keys()).sort((x, y) => a[y] - a[x]);
      const net = Array.from(L, (l, t) => l - F.solar * cfS[t] - F.wind * cfW[t]);
      const kTop = p.mode === 'plan' ? 12 : 60;
      resSteps = [...new Set(ord(L).slice(0, kTop).concat(ord(net).slice(0, kTop)))].sort((a, b) => a - b);
      for (const t of resSteps) {
        const firm = (F.CCGT + F.OCGT + F.coal + F.gas_steam) * avTh[t] + F.nuclear * avNu + F.solar * cfS[t] + F.wind * cfW[t] + 0.25 * F.bat_E + HY[t] + OT[t]
          + p.large_load_gw * 1000 * p.dc_flex_share;
        const rm = 1 + p.reserve_margin;
        row([[B('CCGT'), avTh[t]], [B('OCGT'), avTh[t]], [B('nuclear'), avNu], [B('solar'), cfS[t]], [B('wind'), cfW[t]], [B('batE'), 0.25],
          [B('DR'), p.vpp_availability], [B('EE'), rm * WS[t]]], rm * L[t] - firm, Infinity, 'res');
      }
    }
    const model = { numCols: ncol, numRows: rlo.length, colCost: cost, colLower: lo, colUpper: up,
      rowLower: Float64Array.from(rlo), rowUpper: Float64Array.from(rup),
      matrix: { format: 'csr', numRows: rlo.length, numCols: ncol, starts: Int32Array.from(starts), indices: Int32Array.from(idx), values: Float64Array.from(val) } };
    return { model, p, I, T, V, balRow, resSteps, X, B };
  }

  // ---------- read results ----------
  function summarize(ctx, x, dual, objective) {
    const { p, I, T, V, X, B, balRow } = ctx, { n, L, OT, WS, cfS, cfW, w, F } = I;
    const sumW = I.weights.reduce((a, b) => a + b, 0), ann = 365 / sumW;   // dispatch windows are not annualized unless asked
    const N = {}; for (const k of BUILD) N[k] = x[B(k)];
    const gen = {}; for (const v of GEN) gen[v] = 0;
    let curt = 0, direct = 0, life = 0, ue = 0, ueHours = 0, maxShort = 0, varCost = 0, fuel = 0, carbonCost = 0, eeE = 0, otE = 0;
    const shortDays = new Set();
    const em = p.carbon_basis === 'lifecycle' ? 'l' : 'd';
    for (let t = 0; t < n; t++) {
      const ww = w[t] * STEP;
      for (const v of GEN) { const q = x[X(t, v)]; gen[v] += q * ww; if (v !== 'u' && v !== 'soc') { direct += q * ww * V[v].d; life += q * ww * V[v].l; varCost += q * ww * V[v].c; carbonCost += q * ww * p.carbon_price * V[v][em]; } }
      curt += ((F.solar + N.solar) * cfS[t] - x[X(t, 's')] + (F.wind + N.wind) * cfW[t] - x[X(t, 'wi')]) * ww;
      const u = x[X(t, 'u')]; if (u > 1) { ue += u * ww; ueHours += STEP * w[t]; maxShort = Math.max(maxShort, u); shortDays.add(I.dayOf[t]); }
      eeE += N.EE * WS[t] * ww; otE += OT[t] * ww;
    }
    life += N.batE * BAT_EMB_T_PER_MWH / LIFE.bat / ann;
    const fixedNew = ['solar', 'wind', 'CCGT', 'OCGT', 'nuclear', 'batP', 'batE'].reduce((a, k) => a + N[k] * T[k].fixed, 0) + N.DR * p.vpp_cost_kw_yr * 1000;
    const capex = ['solar', 'wind', 'CCGT', 'OCGT', 'nuclear', 'batP', 'batE'].reduce((a, k) => a + N[k] * T[k].capex, 0);
    const eeCost = N.EE * p.ee_cost_mwh * I.WS.reduce((a, v, t) => a + v * w[t] * STEP, 0);
    const voll = gen.u * p.voll;
    let price = null;
    if (dual) { let s = 0, q = 0; for (let t = 0; t < n; t++) { const pr = dual[balRow[t]] / (w[t] * STEP); s += pr * L[t] * w[t]; q += L[t] * w[t]; } price = s / q; }
    const scale = p.mode === 'dispatch' ? 1 : ann;
    const TWh = v => v * scale / 1e6;
    const peak = Math.max(...L);
    return {
      mode: p.mode, target_year: p.target_year, weather_year: p.weather_year, climate: p.climate,
      steps: n, days: I.dayList.length,
      peak_gw: peak / 1000, energy_twh: TWh(L.reduce((a, v, t) => a + v * w[t] * STEP, 0)),
      existing_mw: F, new_mw: { solar: N.solar, wind: N.wind, CCGT: N.CCGT, OCGT: N.OCGT, nuclear: N.nuclear, battery_mw: N.batP, battery_mwh: N.batE, vpp: N.DR },
      ee_share: N.EE, ee_twh: TWh(eeE),
      gen_twh: { solar: TWh(gen.s), wind: TWh(gen.wi), gas_cc: TWh(gen.ccO + gen.ccN), gas_peaker: TWh(gen.gtO + gen.gtN), gas_steam: TWh(gen.st), coal: TWh(gen.co), nuclear: TWh(gen.nu), hydro: TWh(gen.hy), imports: TWh(gen.im), other_fixed: TWh(otE), battery_out: TWh(gen.dis), flexible_demand: TWh(gen.drd), datacenter_curtailed: TWh(gen.dc) },
      curtail_twh: TWh(curt),
      capex_busd: capex / 1e9,
      cost_busd: { new_fixed: fixedNew / 1e9, efficiency: eeCost / 1e9, operating: varCost * scale / 1e9, unserved_penalty: voll * scale / 1e9, carbon_charge: carbonCost * scale / 1e9,
        total_excl_carbon: (fixedNew + eeCost + varCost * scale + voll * scale) / 1e9 },
      objective_busd: objective / 1e9,
      emissions_mt: { direct: direct * scale / 1e6, lifecycle: life * scale / 1e6 },
      unserved_gwh: gen.u * scale / 1000, short_hours: ueHours * (p.mode === 'dispatch' ? 1 : ann), short_days: shortDays.size, max_short_mw: maxShort,
      avg_price_usd_mwh: price,
      annual_scale: scale,
    };
  }
  function series(ctx, x) {        // per-step dispatch for charts
    const { I, X } = ctx, out = { load: Array.from(I.L), dT: Array.from(I.dT) };
    for (const v of ['s', 'wi', 'ccO', 'ccN', 'gtO', 'gtN', 'nu', 'co', 'st', 'hy', 'im', 'dis', 'ch', 'drd', 'dru', 'dc', 'u']) out[v] = Array.from({ length: I.n }, (_, t) => x[X(t, v)]);
    out.ee = Array.from(I.WS, v => v * x[ctx.B('EE')]);
    out.ot = Array.from(I.OT);
    return out;
  }
  function solveWith(highs, data, p) {
    const t0 = Date.now(), ctx = build(data, p);
    const model = highs.createModel(ctx.model);
    try {
      model.options.set({ output_flag: false });
      model.run();
      const st = model.getModelStatus();
      if (st !== highs.constants.modelStatus.optimal) return { status: 'not optimal (' + st + ')', rows: ctx.model.numRows, cols: ctx.model.numCols };
      const sol = model.getSolution(), obj = model.getObjectiveValue();
      const res = summarize(ctx, sol.colValue, sol.rowDual, obj);
      res.status = 'optimal'; res.solve_ms = Date.now() - t0; res.rows = ctx.model.numRows; res.cols = ctx.model.numCols;
      res.series = series(ctx, sol.colValue);
      res.build = Object.fromEntries(BUILD.map(k => [k, sol.colValue[ctx.B(k)]]));
      res.params = ctx.p;
      return res;
    } finally { model.dispose(); }
  }
  const api = { DEFAULTS, BUILD, GEN, STEP, SPD, build, summarize, solveWith, merge, techs, inputs, crf };
  if (typeof module !== 'undefined' && module.exports) module.exports = api; else root.CGOpt = api;
})(typeof self !== 'undefined' ? self : this);
