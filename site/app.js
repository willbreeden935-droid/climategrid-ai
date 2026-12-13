/* ClimateGrid AI v0.4 front end. Plain JavaScript, no build step.
   Reads data.json (world layer), regions/index.json and regions/<REGION>.json (optimizer inputs + demand model, climate and
   history for one of the 13 EIA-930 regions or the Lower 48); the optimizer runs in opt-worker.js. */
'use strict';
{
const $ = s => document.querySelector(s), $$ = s => [...document.querySelectorAll(s)];
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const f0 = v => v == null || !isFinite(v) ? '–' : Math.round(v).toLocaleString('en-US');
const f1 = v => v == null || !isFinite(v) ? '–' : (+v).toLocaleString('en-US', { maximumFractionDigits: 1, minimumFractionDigits: 1 });
const f2 = v => v == null || !isFinite(v) ? '–' : (+v).toLocaleString('en-US', { maximumFractionDigits: 2, minimumFractionDigits: 2 });
const usd = (v, fmt = f0, suf = '') => (v < 0 ? '−$' : '$') + fmt(Math.abs(v)) + suf;
const LAB = { obs: 'Observed', est: 'Estimated', fc: 'Forecast', asm: 'Assumption', syn: 'Synthetic' };
const lab = (k, t) => `<span class="lab ${k}">${esc(t || LAB[k])}</span>`;
const kpis = items => `<div class="kpis">${items.map(([b, s, bad, small]) => `<div class="kpi ${bad ? 'bad' : ''}"><b>${b}</b><span>${s}</span>${small ? `<small>${small}</small>` : ''}</div>`).join('')}</div>`;

// ---------- colour + pattern system (Okabe-Ito; every series also has a text label and a pattern or dash) ----------
const TECH = {
  solar: { l: 'Solar', c: '#E69F00', p: null }, wind: { l: 'Wind', c: '#56B4E9', p: 'pdiag' },
  gas_cc: { l: 'Gas combined cycle', c: '#8c8c8c', p: 'phatch' }, gas_peaker: { l: 'Gas peaker', c: '#D55E00', p: 'pcross' },
  gas_steam: { l: 'Old gas steam', c: '#5a5a5a', p: 'phatch' }, coal: { l: 'Coal', c: '#2b2b2b', p: 'pdots' },
  nuclear: { l: 'Nuclear', c: '#CC79A7', p: 'pdots' }, battery: { l: 'Batteries', c: '#0072B2', p: 'pvert' },
  vpp: { l: 'Virtual power plants', c: '#009E73', p: 'pdiag' }, ee: { l: 'Efficiency', c: '#F0E442', p: null },
  dc: { l: 'Paused data centers', c: '#1b6e5a', p: 'pvert' }, unserved: { l: 'Unserved (blackout)', c: '#b00020', p: 'pcross' },
  hydro: { l: 'Hydro', c: '#3d7ea6', p: 'pvert' }, imports: { l: 'Imports from neighbours', c: '#a8a8a8', p: 'pdots' }, other: { l: 'Other (geothermal, biomass)', c: '#7a6a4f', p: 'pdiag' },
};
document.body.insertAdjacentHTML('afterbegin', `<svg width="0" height="0" style="position:absolute" aria-hidden="true"><defs>
<pattern id="phatch" width="6" height="6" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><rect width="6" height="6" fill="none"/><line x1="0" y1="0" x2="0" y2="6" stroke="rgba(255,255,255,.55)" stroke-width="2"/></pattern>
<pattern id="pdiag" width="8" height="8" patternUnits="userSpaceOnUse" patternTransform="rotate(-45)"><line x1="0" y1="0" x2="0" y2="8" stroke="rgba(255,255,255,.45)" stroke-width="1.5"/></pattern>
<pattern id="pcross" width="7" height="7" patternUnits="userSpaceOnUse"><path d="M0 0L7 7M7 0L0 7" stroke="rgba(255,255,255,.6)" stroke-width="1.3"/></pattern>
<pattern id="pdots" width="6" height="6" patternUnits="userSpaceOnUse"><circle cx="3" cy="3" r="1.3" fill="rgba(255,255,255,.65)"/></pattern>
<pattern id="pvert" width="5" height="5" patternUnits="userSpaceOnUse"><line x1="2.5" y1="0" x2="2.5" y2="5" stroke="rgba(255,255,255,.5)" stroke-width="1.5"/></pattern>
<pattern id="pnew" width="6" height="6" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><line x1="0" y1="0" x2="0" y2="6" stroke="rgba(255,255,255,.75)" stroke-width="2.5"/></pattern>
</defs></svg>`);
const swatch = (k, w = 16) => { const t = TECH[k]; return `<svg width="${w}" height="12" aria-hidden="true" style="vertical-align:-1px;margin-right:6px"><rect width="${w}" height="12" rx="2" fill="${t.c}"/>${t.p ? `<rect width="${w}" height="12" rx="2" fill="url(#${t.p})"/>` : ''}</svg>`; };
const tip = $('#tip');
function showTip(e, html) { tip.innerHTML = html; tip.style.display = 'block'; tip.style.left = Math.min(e.clientX + 14, innerWidth - 270) + 'px'; tip.style.top = (e.clientY + 14) + 'px'; }
function hideTip() { tip.style.display = 'none'; }
const bars = (el, items, max, fmt = f1, unit = '') => { max = max || Math.max(...items.map(i => Math.abs(i.v)), 1e-9);
  el.innerHTML = items.map(i => `<div class="row"><span>${i.k ? swatch(i.k, 12) : ''}${esc(i.l)}</span><span class="bar"><i style="width:${Math.max(0, Math.abs(i.v) / max * 100)}%;background:${i.c || (i.k ? TECH[i.k].c : 'var(--oi-blue)')}${i.k && TECH[i.k].p ? `;background-image:none` : ''}"></i></span><span class="v">${fmt(i.v)}${unit}</span></div>`).join(''); };

// ---------- generic line chart (d3 scales) ----------
function line(svg, series, o = {}) {
  if (typeof d3 === 'undefined') { svg.outerHTML = '<p class="note">Chart library could not load.</p>'; return; }
  const draw = () => {
    const W = svg.clientWidth || 600, H = +svg.getAttribute('height'), m = { l: 56, r: o.r ?? 16, t: 14, b: 28 };
    const xs = series.flatMap(s => s.pts.map(p => p[0])), ys = series.flatMap(s => s.pts.flatMap(p => p.length > 2 ? [p[1], p[2]] : [p[1]])).concat(o.y0 != null ? [o.y0] : []);
    const x = (o.xtime ? d3.scaleTime() : d3.scaleLinear()).domain(o.xdom || d3.extent(xs)).range([m.l, W - m.r]);
    const y = d3.scaleLinear().domain([o.y0 ?? d3.min(ys), o.y1 ?? d3.max(ys)]).nice().range([H - m.b, m.t]);
    let h = y.ticks(5).map(t => `<line x1="${m.l}" x2="${W - m.r}" y1="${y(t)}" y2="${y(t)}" stroke="var(--line)"/><text x="${m.l - 6}" y="${y(t) + 4}" text-anchor="end">${esc(o.yfmt ? o.yfmt(t) : t.toLocaleString('en-US'))}</text>`).join('');
    h += x.ticks(Math.max(2, Math.floor(W / 110))).map(t => `<text x="${x(t)}" y="${H - 8}" text-anchor="middle">${esc(o.xfmt ? o.xfmt(t) : t)}</text>`).join('');
    for (const s of series) {
      if (s.band) { const a = d3.area().x(d => x(d[0])).y0(d => y(d[1])).y1(d => y(d[2]))(s.pts); h += `<path d="${a}" fill="${s.c}" opacity=".18"/>`; continue; }
      h += `<path d="${d3.line().x(d => x(d[0])).y(d => y(d[1]))(s.pts)}" fill="none" stroke="${s.c}" stroke-width="${s.w || 2}" ${s.dash ? `stroke-dasharray="${s.dash}"` : ''}/>`;
      if (s.dots) h += s.pts.map(d => `<circle cx="${x(d[0])}" cy="${y(d[1])}" r="${s.r || 4}" fill="${s.c}" ${s.hollow ? 'fill-opacity="0" stroke-width="2" stroke="' + s.c + '"' : ''}/>`).join('');
      if (s.label) { const p = s.pts[s.pts.length - 1]; h += `<text x="${Math.min(x(p[0]) + 6, W - 4)}" y="${y(p[1]) + 4}" style="fill:var(--ink);font-weight:700" ${x(p[0]) + 6 > W - 60 ? 'text-anchor="end" dy="-8"' : ''}>${esc(s.label)}</text>`; }
    }
    if (o.ylab) h += `<text x="${m.l}" y="${m.t - 2}" dy="-2" style="font-weight:700">${esc(o.ylab)}</text>`;
    if (o.ann) h += o.ann(x, y, W, H, m);
    svg.innerHTML = h; svg._x = x; svg._y = y;
  };
  svg._draw = draw; if (!svg._ro) { svg._ro = new ResizeObserver(() => svg._draw()); svg._ro.observe(svg); } draw();
}
// stacked dispatch chart: layers [{k, v:[...]}], load line, optional shortfall
function stackChart(svg, layers, load, o = {}) {
  if (typeof d3 === 'undefined') return;
  const draw = () => {
    const W = svg.clientWidth || 700, H = +svg.getAttribute('height'), m = { l: 52, r: 12, t: 14, b: 30 }, n = load.length;
    const x = d3.scaleLinear().domain([0, n]).range([m.l, W - m.r]);
    const tot = Array.from({ length: n }, (_, t) => layers.reduce((a, L) => a + Math.max(0, L.v[t]), 0));
    const y = d3.scaleLinear().domain([0, Math.max(d3.max(tot), d3.max(load)) * 1.05 / 1000]).nice().range([H - m.b, m.t]);
    let h = y.ticks(5).map(t => `<line x1="${m.l}" x2="${W - m.r}" y1="${y(t)}" y2="${y(t)}" stroke="var(--line)"/><text x="${m.l - 6}" y="${y(t) + 4}" text-anchor="end">${t}</text>`).join('');
    const base = new Float64Array(n);
    for (const L of layers) {
      const pts = []; for (let t = 0; t < n; t++) { const a = base[t], b = a + Math.max(0, L.v[t]); pts.push([t, a, b], [t + 1, a, b]); base[t] = b; }
      const ar = d3.area().x(d => x(d[0])).y0(d => y(d[1] / 1000)).y1(d => y(d[2] / 1000))(pts);
      const T = TECH[L.k]; h += `<path d="${ar}" fill="${T.c}"/>` + (T.p ? `<path d="${ar}" fill="url(#${T.p})"/>` : '');
    }
    const lp = []; for (let t = 0; t < n; t++) lp.push([t, load[t]], [t + 1, load[t]]);
    h += `<path d="${d3.line().x(d => x(d[0])).y(d => y(d[1] / 1000))(lp)}" fill="none" stroke="var(--ink)" stroke-width="2" stroke-dasharray="6 3"/>`;
    if (o.xlabels) { const every = Math.max(1, Math.ceil(o.xlabels.length / Math.max(2, Math.floor(W / 90)))); o.xlabels.forEach((s, i) => { if (i % every === 0) h += `<text x="${x(i * (n / o.xlabels.length))}" y="${H - 10}">${esc(s)}</text>`; }); }
    h += `<text x="${m.l}" y="${m.t - 2}" style="font-weight:700">GW</text>`;
    svg.innerHTML = h;
    svg.onmousemove = e => { const r = svg.getBoundingClientRect(), t = Math.floor(x.invert(e.clientX - r.left)); if (t < 0 || t >= n) return hideTip();
      showTip(e, `<b>${esc(o.tlabel ? o.tlabel(t) : 'Step ' + t)}</b><br>Demand ${f1(load[t] / 1000)} GW<br>` + layers.filter(L => L.v[t] > 1).map(L => `${esc(TECH[L.k].l)} ${f1(L.v[t] / 1000)} GW`).join('<br>')); };
    svg.onmouseleave = hideTip;
  };
  svg._draw = draw; if (!svg._ro) { svg._ro = new ResizeObserver(() => svg._draw()); svg._ro.observe(svg); } draw();
}
const stackLegend = ks => `<div class="legend">${ks.map(k => `<span>${swatch(k)}${esc(TECH[k].l)}</span>`).join('')}<span><svg width="26" height="8"><line x1="0" y1="4" x2="26" y2="4" stroke="var(--ink)" stroke-width="2" stroke-dasharray="6 3"/></svg>Demand (dashed)</span></div>`;

// ---------- state ----------
let D = null, O = null, REG = null, USMAP = null;   // data.json, regions/<R>.json, regions/index.json, us_states.json
const RCACHE = {};
const DEF = { region: 'US48', coal_price: 2.5, target_year: 2040, weather_year: 2025, climate: 'ssp245', extra_dT: 0, growth: 0.02, large_load_gw: 0, dc_flex_share: 0,
  cost_scenario: 'Moderate', gas_price: 3.15, carbon_price: 0, carbon_basis: 'direct', discount: 0.07, reserve_margin: 0.15, voll: 10000, mode: 'plan',
  allow: { solar: true, wind: true, CCGT: true, OCGT: true, nuclear: true, battery: true, vpp: true, ee: true, imports: true },
  vpp_max_share: 0.10, vpp_hours: 4, vpp_rebound: 0.10, vpp_availability: 0.85, vpp_cost_kw_yr: 45, import_price: 60 };
let P = JSON.parse(JSON.stringify(DEF));
try { const s = JSON.parse(localStorage.getItem('cg4-params') || 'null'); if (s) { Object.assign(P, s); P.allow = Object.assign({}, DEF.allow, s.allow); } } catch (e) { }
{ const q = new URLSearchParams(location.search).get('region'); if (q) P.region = q.toUpperCase(); }
const saveP = () => { try { localStorage.setItem('cg4-params', JSON.stringify(P)); } catch (e) { } };
let LAST = null;                      // last optimizer result (plan) for the current region
try { LAST = JSON.parse(localStorage.getItem('cg4-last') || 'null'); } catch (e) { }
const saveLast = r => { LAST = r; try { const c = Object.assign({}, r); delete c.series; localStorage.setItem('cg4-last', JSON.stringify(c)); } catch (e) { } };
// region names for copy: RN() "Texas" or "the Lower 48", RNC() capitalised form
const THE = { CAR: 'the Carolinas', CENT: 'the Central region', MIDA: 'the Mid-Atlantic', MIDW: 'the Midwest', NW: 'the Northwest', SE: 'the Southeast', SW: 'the Southwest', US48: 'the Lower 48' };
const RN = () => O ? (THE[O.region] || O.region_name) : '';
const RNC = () => O ? (O.region === 'US48' ? 'Lower 48' : O.region_name) : '';
const IS48 = () => O && O.region === 'US48';
const S = { wmetric: 'cagr10' };
const CLN = { none: "today's climate", ssp245: 'moderate warming (SSP2-4.5)', ssp585: 'high emissions (SSP5-8.5)' };

// ---------- solver worker + job queue display ----------
let worker = null, seq = 0; const pending = {};
function getWorker() {
  if (worker) return worker;
  worker = new Worker('opt-worker.js');
  worker.onmessage = e => {
    const m = e.data, j = pending[m.jobId];
    if (m.type === 'error' && m.jobId == null) { Object.values(pending).forEach(p => { p.row.className = 'job err'; p.row.querySelector('.st').textContent = m.message; p.rej(new Error(m.message)); }); return; }
    if (!j) return;
    if (m.type === 'progress') { j.row.className = 'job ' + (m.stage === 'solving' ? 'run' : ''); j.row.querySelector('.st').textContent = m.stage === 'solving' ? 'solving…' : 'queued'; }
    if (m.type === 'done') { delete pending[m.jobId]; const r = m.result; const ok = r.status === 'optimal';
      j.row.className = 'job ' + (ok ? 'ok' : 'err'); j.row.querySelector('.st').textContent = ok ? `${f0(r.solve_ms)} ms · ${f0(r.cols)} variables` : r.status; ok ? j.res(r) : j.rej(new Error(r.status)); }
    if (m.type === 'error') { delete pending[m.jobId]; j.row.className = 'job err'; j.row.querySelector('.st').textContent = m.message; j.rej(new Error(m.message)); }
  };
  worker.onerror = e => { Object.values(pending).forEach(p => { p.row.className = 'job err'; p.row.querySelector('.st').textContent = 'solver error'; }); };
  return worker;
}
function job(label, params, list) {
  const id = ++seq, row = document.createElement('div'); row.className = 'job'; row.innerHTML = `<span class="ic2" aria-hidden="true"></span><span>${esc(label)}</span><span class="st">queued</span>`;
  if (list) list.appendChild(row);
  return new Promise((res, rej) => { pending[id] = { res, rej, row }; getWorker().postMessage({ type: 'run', jobId: id, params }); });
}
const clearJobs = el => { el.innerHTML = ''; };
const nowParams = extra => Object.assign(JSON.parse(JSON.stringify(P)), extra || {});

// ---------- routing ----------
const VIEWS = ['dashboard', 'demand', 'scenarios', 'extreme', 'optimizer', 'vpp', 'investment', 'emissions', 'validation', 'sources'];
const ALIAS = { overview: 'dashboard', planner: 'optimizer', world: 'scenarios', tradeoffs: 'optimizer', carbon: 'emissions', avoided: 'vpp', explain: 'optimizer', workspace: 'demand', watch: 'sources', method: 'validation' };
const R = {};
function route() {
  let h = location.hash.slice(1); h = ALIAS[h] || h; const v = VIEWS.includes(h) ? h : 'dashboard';
  $$('section.view').forEach(s => s.classList.toggle('on', s.id === 'v-' + v));
  $$('nav.tabs a').forEach(a => { a.removeAttribute('aria-current'); if (a.getAttribute('href') === '#' + v) a.setAttribute('aria-current', 'page'); });
  const a = $(`nav.tabs a[href="#${v}"]`); a && a.scrollIntoView({ block: 'nearest', inline: 'nearest' });
  if (D && O) { try { R[v] && R[v](); } catch (e) { console.error(v, e); } }
  scrollTo(0, 0);
}
addEventListener('hashchange', route);
function syncSeg() { $$('.seg').forEach(g => { const k = g.dataset.k; g.querySelectorAll('button').forEach(b => b.setAttribute('aria-pressed', String(b.dataset.v == S[k]))); }); }
document.addEventListener('click', e => { const b = e.target.closest('.seg button'); if (!b) return; S[b.parentElement.dataset.k] = b.dataset.v; syncSeg(); const v = location.hash.slice(1) || 'dashboard'; R[ALIAS[v] || v]?.(); });
// range inputs show their value in the sibling <output>
function bindOut(inp, fmt) { const o = inp.parentElement.querySelector('output'); const u = () => { if (o) o.textContent = fmt ? fmt(+inp.value) : inp.value; }; inp.addEventListener('input', u); u(); }

// ---------- 1 dashboard ----------
let dashDone = false, dashMs = null;
R.dashboard = () => {
  $('#o-thru').textContent = D.demand.span[1];
  const c50 = D.climate.scen.ssp245_2050, v = D.demand.validation.peak_mw;
  $('#o-figs').innerHTML = [[`+${f1(c50.dT_jja.mean)}°C`, `${esc(RNC())} summer warming by 2050 (3 NASA CMIP6 models, SSP2-4.5)`], [`+${f1(c50.peak_pct_mean.mean)}%`, 'added to the yearly peak by heat alone'],
    [`${f1(v.C_gradient_boosting.test_mape_level_adjusted)}%`, 'AI peak-forecast error on days it never saw'], [`${O.years.length}`, 'observed weather years (2019-2025), incl. Winter Storm Uri, Elliott and record heat'], [`<span id="o-ms">${dashMs ? f0(dashMs) + ' ms' : '…'}</span>`, 'to solve a full grid plan in your browser']].map(([b, s]) => `<div><b>${b}</b><span>${s}</span></div>`).join('');
  const IC = { learn: '<path d="M3 3v18h18"/><path d="m7 14 4-4 3 3 5-6"/>', warm: '<path d="M14 14.8V4a2 2 0 0 0-4 0v10.8a4 4 0 1 0 4 0z"/>', search: '<circle cx="11" cy="11" r="7"/><path d="m21 21-4.3-4.3"/>', storm: '<path d="M4 14a5 5 0 0 1 2-9.6A7 7 0 0 1 19 8a4 4 0 0 1 1 7.9"/><path d="m11 13-2 4h4l-2 4"/>', globe: '<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3a14 14 0 0 1 0 18M12 3a14 14 0 0 0 0 18"/>', home: '<path d="M3 11 12 4l9 7"/><path d="M5 10v10h14V10"/><path d="M10 20v-5h4v5"/>', leaf: '<path d="M11 20A7 7 0 0 1 4 13c0-7 9-10 16-10 0 7-3 16-9 17z"/><path d="M4 21c4-6 8-9 12-11"/>', coin: '<circle cx="12" cy="12" r="9"/><path d="M15 9a3 3 0 0 0-3-1.5c-2 0-3 1-3 2.2 0 3 6 1.6 6 4.6 0 1.2-1.2 2.2-3 2.2a3.4 3.4 0 0 1-3-1.6M12 6v1.5M12 16.5V18"/>', check: '<path d="M20 6 9 17l-5-5"/>', db: '<ellipse cx="12" cy="5" rx="8" ry="3"/><path d="M4 5v14c0 1.7 3.6 3 8 3s8-1.3 8-3V5M4 12c0 1.7 3.6 3 8 3s8-1.3 8-3"/>' };
  const ic = k => `<div class="ic"><svg viewBox="0 0 24 24">${IC[k]}</svg></div>`;
  $('#o-links').innerHTML = [['demand', 'learn', 'Future electricity demand', 'Heat, growth and large loads, with uncertainty bands.'], ['scenarios', 'globe', 'Climate scenarios', 'Monthly warming to 2060, a live 7-day forecast, and a world map.'], ['extreme', 'storm', 'Extreme weather', 'Run a grid through a winter storm or record heat, then make it worse.'], ['optimizer', 'search', 'Capacity optimizer', 'Set every assumption; HiGHS solves the plan live.'], ['vpp', 'home', 'Virtual power plants', 'What flexible demand is really worth, limits included.'], ['investment', 'coin', 'Investment risk', 'Cash flow, NPV and stranded-asset risk for one asset.'], ['emissions', 'leaf', 'Avoided emissions', 'What a new project avoids in each future year.'], ['validation', 'check', 'Research validation', 'Tests, reproducibility and known limits.'], ['sources', 'db', 'Data sources', 'Every dataset, its freshness and its label.']]
    .map(([h, k, t, p]) => `<a class="card" href="#${h}" style="text-decoration:none;color:inherit">${ic(k)}<h3>${t}</h3><p class="note" style="margin:0">${p}</p></a>`).join('');
  $('#o-labels').innerHTML = `${lab('obs')} measured data. ${lab('est')} produced by a fitted model. ${lab('fc')} a projection of the future. ${lab('asm')} a value you or we chose. ${lab('syn')} made-up data for illustration (none is used in results).`;
  drawUSMap(); drawStripes();
  if (dashDone) return; dashDone = true;
  const p = nowParams({ mode: 'plan' }); $('#o-win').textContent = `optimizer · ${p.target_year} · ${p.climate === 'none' ? 'no warming' : ({ ssp245: 'SSP2-4.5', ssp585: 'SSP5-8.5' })[p.climate]} · +${f1(p.growth * 100)}%/yr`;
  job('Default plan', p).then(r => {
    dashMs = r.solve_ms; if ($('#o-ms')) $('#o-ms').textContent = f0(r.solve_ms) + ' ms';
    $('#o-title').textContent = `What a ${r.target_year} ${IS48() ? 'Lower-48' : RNC()} grid adds at least cost`;
    $('#o-psub').textContent = `Peak ${f1(r.peak_gw)} GW. Change any assumption on the optimizer page.`;
    const n = r.new_mw, items = [['solar', n.solar], ['wind', n.wind], ['gas_cc', n.CCGT], ['gas_peaker', n.OCGT], ['nuclear', n.nuclear], ['battery', n.battery_mw], ['vpp', n.vpp]];
    const mx = Math.max(...items.map(i => i[1]), 1);
    $('#o-chart').innerHTML = `<div class="rows" style="gap:7px">` + items.map(([k, v]) => `<div class="row"><span>${swatch(k, 12)}${TECH[k].l}</span><span class="bar"><i style="width:${v / mx * 100}%;background:${TECH[k].c}"></i></span><span class="v">${f1(v / 1000)} GW</span></div>`).join('') + `</div>
      <div class="kpis" style="margin-top:14px;background:transparent;border-color:rgba(255,255,255,.15);grid-template-columns:repeat(3,minmax(0,1fr))">${[[`$${f1(r.cost_busd.total_excl_carbon)}B`, 'a year'], [`${f0(r.emissions_mt.lifecycle)} Mt`, 'CO₂e a year, lifecycle'], [`${f1(r.unserved_gwh)} GWh`, 'unserved']].map(([b, s]) => `<div class="kpi" style="background:rgba(255,255,255,.04)"><b style="color:#fff;font-size:20px">${b}</b><span style="color:#9fb0c6">${s}</span></div>`).join('')}</div>`;
  }).catch(e => { $('#o-title').textContent = 'The solver could not run in this browser.'; $('#o-psub').textContent = String(e.message || e); });
};
// animated power-flow lines over the hero
{ const cv = $('#flow'); if (cv && !matchMedia('(prefers-reduced-motion: reduce)').matches) { const c = cv.getContext('2d'); let W, H, Pp = []; const rs = () => { W = cv.width = cv.clientWidth * devicePixelRatio; H = cv.height = cv.clientHeight * devicePixelRatio; Pp = Array.from({ length: 70 }, () => ({ x: Math.random() * W, y: Math.random() * H, v: .4 + Math.random() * 1.6, l: 40 + Math.random() * 160, h: Math.random() < .25 })); }; rs(); addEventListener('resize', rs);
  const tick = () => { if (!$('#v-dashboard').classList.contains('on')) { requestAnimationFrame(tick); return; } c.clearRect(0, 0, W, H); for (const p of Pp) { const g = c.createLinearGradient(p.x - p.l, 0, p.x, 0); g.addColorStop(0, 'rgba(255,255,255,0)'); g.addColorStop(1, p.h ? 'rgba(230,159,0,.9)' : 'rgba(86,180,233,.7)'); c.strokeStyle = g; c.lineWidth = 1.4 * devicePixelRatio; c.beginPath(); c.moveTo(p.x - p.l, p.y); c.lineTo(p.x, p.y); c.stroke(); p.x += p.v * devicePixelRatio; if (p.x - p.l > W) { p.x = 0; p.y = Math.random() * H; } } requestAnimationFrame(tick); }; tick(); } }

// ---------- 2 demand ----------
const climPct = (sc, y, k = 'mean') => { if (sc === 'none' || y <= 2020) return 0; const pts = [[2020, 0]].concat([2030, 2035, 2040, 2050].map(Y => [Y, D.climate.scen[`${sc}_${Y}`].peak_pct_mean[k]]));
  if (y >= 2050) return pts[4][1] * (y - 2020) / 30; for (let i = 1; i < pts.length; i++) if (y <= pts[i][0]) { const [a, va] = pts[i - 1], [b, vb] = pts[i]; return va + (vb - va) * (y - a) / (b - a); } };
R.demand = () => {
  const dm = D.demand, rs = dm.response;
  const sc = $('#d-scen').value, gr = +$('#d-gr').value / 100, ll = +$('#d-ll').value;
  const H = D.history, p25 = H.find(h => h.year === 2025).peak_gw;
  // peak-error interval from test days (ratio observed / forecast)
  const ts = dm.test_series, rat = ts.obs.map((o, i) => o / ts.gbm[i]).sort((a, b) => a - b), q = p => rat[Math.floor(p * (rat.length - 1))];
  const lo = q(0.1), hi = q(0.9);
  const yrs = d3.range(2025, 2051), llY = y => ll * Math.min(1, Math.max(0, (y - 2025) / 10));
  const base = y => p25 * Math.pow(1 + gr, y - 2025);
  const mid = yrs.map(y => [y, base(y) * (1 + climPct(sc, y) / 100) + llY(y)]);
  const band = yrs.map(y => [y, base(y) * (1 + climPct(sc, y, 'min') / 100) * lo + llY(y), base(y) * (1 + climPct(sc, y, 'max') / 100) * hi + llY(y)]);
  const noclim = yrs.map(y => [y, base(y) + llY(y)]);
  const obs = H.map(h => [h.year, h.peak_gw]);
  $('#d-pleg').innerHTML = `<span><svg width="26" height="8"><line x1="0" y1="4" x2="26" y2="4" stroke="var(--oi-verm)" stroke-width="3"/></svg>With climate change (solid)</span><span><svg width="26" height="8"><line x1="0" y1="4" x2="26" y2="4" stroke="var(--oi-blue)" stroke-width="2" stroke-dasharray="6 4"/></svg>Growth only, today's climate (dashed)</span><span><svg width="12" height="12"><circle cx="6" cy="6" r="4.5" fill="var(--oi-black)"/></svg>Observed yearly peak</span><span><i style="background:var(--oi-verm);opacity:.3;height:12px"></i>Uncertainty band</span>`;
  line($('#d-path'), [{ band: true, pts: band, c: 'var(--oi-verm)' }, { pts: noclim, c: 'var(--oi-blue)', dash: '6 4' }, { pts: mid, c: 'var(--oi-verm)', w: 3, label: f0(mid[mid.length - 1][1]) + ' GW' }, { pts: obs, c: 'var(--oi-black)', dots: true, w: 0 }], { ylab: 'GW', xdom: [2019, 2050], xfmt: t => String(t), r: 70 });
  const c50 = sc === 'none' ? 0 : climPct(sc, 2050);
  $('#d-pathnote').textContent = `By 2050: ${f0(mid[mid.length - 1][1])} GW (range ${f0(band[band.length - 1][1])} to ${f0(band[band.length - 1][2])} GW). Growth of ${f1(gr * 100)}% a year adds ${f0(base(2050) - p25)} GW; climate adds about ${f1(c50)}% (${f0(base(2050) * c50 / 100)} GW); large loads add ${f0(ll)} GW. The climate effect is separated from growth by holding the economy fixed in the demand model and changing only temperature.`;
  line($('#d-resp'), [{ pts: rs.temp_c.map((t, i) => [t, rs.peak_mw[i] / 1000]), c: 'var(--oi-verm)', w: 3 }], { ylab: 'GW', xfmt: t => t + ' °C' });
  const sg = dm.shap_groups_peak; bars($('#d-shap'), Object.keys(sg).map(k => ({ l: k, v: sg[k], c: 'var(--oi-blue)' })).sort((a, b) => b.v - a.v), 100, f1, '%');
  $('#d-span').textContent = `${ts.date[0]} to ${ts.date[ts.date.length - 1]}`;
  const dt = ts.date.map(d => new Date(d + 'T12:00'));
  line($('#d-val'), [{ pts: dt.map((d, i) => [d, ts.obs[i] / 1000]), c: 'var(--oi-grey)', w: 1.5 }, { pts: dt.map((d, i) => [d, ts.gbm[i] / 1000]), c: 'var(--oi-blue)', w: 1.5, dash: '5 3' }], { xtime: true, xfmt: d3.timeFormat('%b %Y'), ylab: 'GW' });
  const v = dm.validation, M = { A_conventional: 'Conventional (calendar + trend)', B_weather_regression: 'Weather regression', C_gradient_boosting: 'Gradient boosting (AI)' };
  $('#d-metrics').innerHTML = '<thead><tr><th>Model</th><th class="n">Peak error</th><th class="n">Peak error, level adjusted</th><th class="n">Hottest days</th><th class="n">Coldest days</th><th class="n">Daily energy error, level adjusted</th></tr></thead><tbody>' + Object.keys(M).map(k => `<tr><td>${M[k]}</td><td class="n">${f1(v.peak_mw[k].test_mape)}%</td><td class="n">${f1(v.peak_mw[k].test_mape_level_adjusted)}%</td><td class="n">${f1(v.peak_mw[k].test_hot_mape_level_adjusted)}%</td><td class="n">${f1(v.peak_mw[k].test_cold_mape_level_adjusted)}%</td><td class="n">${f1(v.load_mwh[k].test_mape_level_adjusted)}%</td></tr>`).join('') + '</tbody>';
};
['#d-scen', '#d-gr', '#d-ll'].forEach(s => $(s).addEventListener('input', () => R.demand()));
bindOut($('#d-gr'), v => f1(v) + '%'); bindOut($('#d-ll'), v => v + ' GW');
// ---------- workspace ----------
function analyze(ts,vals,unit){
  const n=vals.length; if(n<48){$('#u-res').innerHTML='<p class="note">Need at least 48 hourly rows.</p>';return}
  const sum=vals.reduce((a,b)=>a+b,0),pk=Math.max(...vals),mean=sum/n,lf=mean/pk,sorted=[...vals].sort((a,b)=>b-a);
  const shave=p=>{const cap=pk*(1-p);let hrs=0,energy=0,maxRun=0,run=0;for(const v of vals){if(v>cap){hrs++;energy+=v-cap;run++;maxRun=Math.max(maxRun,run)}else run=0}return{hrs,energy,maxRun,mw:pk*p}};
  const opts=[0.05,0.10,0.15].map(shave);const u=unit;
  const yr=n/8760, alt=peakerFixedKwYr(), k=u==='kW'?1:1000;
  $('#u-res').innerHTML=`<div class="kpis">${[[f0(pk),'peak ('+u+')'],[f0(sum/yr/(u==='kW'?1e3:1)),'energy per year ('+(u==='kW'?'MWh':'MWh')+')'],[(lf*100).toFixed(0)+'%','load factor (average ÷ peak)'],[f1((pk-sorted[Math.min(n-1,Math.round(n*0.01))])/pk*100)+'%','of the peak happens in the top 1% of hours']].map(([b,s])=>`<div class="kpi"><b>${b}</b><span>${s}</span></div>`).join('')}</div>
  <div class="card" style="margin-top:18px"><h3>Trimming the peak</h3><div class="scroll"><table><thead><tr><th>Cut peak by</th><th class="n">Hours affected / yr</th><th class="n">Longest event (h)</th><th class="n">Energy to shift (${u==='kW'?'kWh':'MWh'}/yr)</th><th class="n">Battery to do it (${u}h)</th><th class="n">Avoided peaker cost ($/yr)</th></tr></thead><tbody>${[5,10,15].map((p,i)=>{const o=opts[i];return `<tr><td>${p}% (${f0(o.mw)} ${u})</td><td class="n">${f0(o.hrs/yr)}</td><td class="n">${o.maxRun}</td><td class="n">${f0(o.energy/yr)}</td><td class="n">${f0(o.mw*o.maxRun)}</td><td class="n">$${f0(o.mw*k*alt)}</td></tr>`}).join('')}</tbody></table></div>
  <p class="note">Avoided cost values each ${u} of peak at the annualized cost of a new gas peaker ($${f0(alt)}/kW‑yr, NREL ATB 2024 Moderate, 2030). The battery size is a simple upper bound (cut × longest event) with no recharge limits. Treat as screening.</p></div>
  <div class="card" style="margin-top:18px"><h3>Load duration curve</h3><svg id="u-ldc" height="220"></svg></div>`;
  const step=Math.max(1,Math.floor(n/400));line($('#u-ldc'),[{pts:sorted.filter((_,i)=>i%step==0).map((v,i)=>[i*step/n*100,v]),c:'var(--oi-blue)',w:2.5}],{xfmt:t=>t+'%',ylab:u})}
function parseCSV(text){const L=text.trim().split(/\r?\n/);const out=[];for(const l of L){const c=l.split(/[,;\t]/);const v=parseFloat(c[c.length-1]);if(isFinite(v))out.push(v)}return out}
$('#u-file').addEventListener('change',async e=>{const f=e.target.files[0];if(!f)return;const v=parseCSV(await f.text());const u=Math.max(...v)>20000?'kW':'MW';analyze(null,v,u)});
const dz=$('#u-drop');dz.addEventListener('dragover',e=>{e.preventDefault()});dz.addEventListener('drop',async e=>{e.preventDefault();const f=e.dataTransfer.files[0];if(f){const v=parseCSV(await f.text());analyze(null,v,Math.max(...v)>20000?'kW':'MW')}});
$('#u-sample').addEventListener('click',()=>analyze(null,D.sample_hourly.mw,'MW'));

// ---------- 3 scenarios ----------
const peakerFixedKwYr = () => { const c = O.cost.Moderate.OCGT, r = 0.07, crf = r / (1 - Math.pow(1 + r, -30)); return c.capex_kw['2030'] * crf + c.fom_kw_yr['2030']; };
R.scenarios = () => {
  const y = +$('#s-yr').value, f = (y - 2020) / 40, m = O.cmip6_dT_month, svg = $('#s-month');
  $('#s-models').textContent = m.models.join(', ');
  const W = svg.clientWidth || 600, H = 260, mg = { l: 44, r: 10, t: 14, b: 28 }, mon = 'JFMAMJJASOND'.split('');
  const mx = Math.max(...m.ssp585, ...m.ssp245) * Math.max(f, 0.25) * 1.15;
  const x = i => mg.l + i * (W - mg.l - mg.r) / 12, bw = (W - mg.l - mg.r) / 12 / 2 - 3, yy = v => H - mg.b - v / mx * (H - mg.t - mg.b);
  let h = [0, 1, 2, 3, 4].filter(t => t <= mx).map(t => `<line x1="${mg.l}" x2="${W - mg.r}" y1="${yy(t)}" y2="${yy(t)}" stroke="var(--line)"/><text x="${mg.l - 6}" y="${yy(t) + 4}" text-anchor="end">${t} °C</text>`).join('');
  mon.forEach((l, i) => { const a = m.ssp245[i] * f, b = m.ssp585[i] * f;
    h += `<rect x="${x(i) + 2}" y="${yy(a)}" width="${bw}" height="${yy(0) - yy(a)}" fill="var(--oi-blue)"><title>${l}: ${f2(a)} °C SSP2-4.5</title></rect>`;
    h += `<rect x="${x(i) + 4 + bw}" y="${yy(b)}" width="${bw}" height="${yy(0) - yy(b)}" fill="var(--oi-verm)"/><rect x="${x(i) + 4 + bw}" y="${yy(b)}" width="${bw}" height="${yy(0) - yy(b)}" fill="url(#pcross)"><title>${l}: ${f2(b)} °C SSP5-8.5</title></rect>`;
    h += `<text x="${x(i) + bw + 3}" y="${H - 8}" text-anchor="middle">${l}</text>`; });
  svg.innerHTML = h;
};
bindOut($('#s-yr')); $('#s-yr').addEventListener('input', () => R.scenarios());
$('#s-nwsgo').addEventListener('click', async () => {
  const el = $('#s-nws'); el.innerHTML = '<p class="note">Contacting the National Weather Service…</p>';
  try {
    if (IS48()) throw new Error('pick one region first: the forecast-to-peak conversion uses that region\'s demand model and weather stations');
    const per = await Promise.all(O.display.stations.map(async ([n, la, lo]) => {
      const pt = await fetch(`https://api.weather.gov/points/${la},${lo}`, { headers: { Accept: 'application/geo+json' } }).then(r => { if (!r.ok) throw new Error(r.status); return r.json(); });
      const fc = await fetch(pt.properties.forecast, { headers: { Accept: 'application/geo+json' } }).then(r => { if (!r.ok) throw new Error(r.status); return r.json(); });
      return fc.properties.periods; }));
    const days = {}; for (const ps of per) for (const p of ps) { const d = p.startTime.slice(0, 10), c = (p.temperatureUnit === 'F' ? (p.temperature - 32) * 5 / 9 : p.temperature); (days[d] ||= { hi: [], lo: [] })[p.isDaytime ? 'hi' : 'lo'].push(c); }
    const rs = D.demand.response, interp = t => { const T = rs.temp_c, Pk = rs.peak_mw; if (t <= T[0]) return Pk[0]; if (t >= T[T.length - 1]) return Pk[Pk.length - 1]; const i = T.findIndex(v => v >= t); return Pk[i - 1] + (Pk[i] - Pk[i - 1]) * (t - T[i - 1]) / (T[i] - T[i - 1]); };
    const rows = Object.entries(days).filter(([, v]) => v.hi.length && v.lo.length).slice(0, 7).map(([d, v]) => { const hi = d3.mean(v.hi), lo = d3.mean(v.lo); return [d, hi, lo, interp((hi + lo) / 2) / 1000]; });
    el.innerHTML = `<table><thead><tr><th>Day</th><th class="n">High °C</th><th class="n">Low °C</th><th class="n">Est. peak GW ${lab('est')}</th></tr></thead><tbody>${rows.map(r => `<tr><td>${esc(new Date(r[0] + 'T12:00').toLocaleDateString('en-US', { weekday: 'short', month: 'short', day: 'numeric' }))}</td><td class="n">${f1(r[1])}</td><td class="n">${f1(r[2])}</td><td class="n">${f1(r[3])}</td></tr>`).join('')}</tbody></table><p class="note">Average of ${NWS_SITES.map(s => s[0]).join(', ')}. The peak estimate ignores weekdays, holidays and growth since 2025, so it is a rough guide only.</p>`;
  } catch (e) { el.innerHTML = `<p class="callout">The forecast could not be loaded from api.weather.gov in this browser (${esc(e.message || e)}). This feature needs a direct internet connection; it does not use any key.</p>`; }
});
R.scenarios_world = async () => {
  const svg = $('#w-map'); if (typeof d3 === 'undefined') return;
  const byIso = Object.fromEntries(D.world.map(c => [c.iso, c])), W2 = D.warming || {};
  const feats = D.shapes.features.filter(f => f.properties.name !== 'Antarctica');
  if (!D._wound) { const fix = p => d3.geoArea({ type: 'Polygon', coordinates: p }) > 2 * Math.PI ? p.map(r => r.slice().reverse()) : p; for (const f of feats) { const g = f.geometry; g.coordinates = g.type === 'Polygon' ? fix(g.coordinates) : g.coordinates.map(fix); } D._wound = 1; }
  const K = S.wmetric, val = f => { const w = W2[f.id]; const iso = w && w.iso3; const c = iso && byIso[iso]; if (K === 'dT') return w ? w.dT_ann : null; return c ? c[K] : null; };
  const labm = { cagr10: ['Demand growth, % a year (last 10 years)', v => f1(v) + '%'], carbon_g_kwh: ['Carbon intensity, g CO₂/kWh', v => f0(v)], dT: ['Projected annual warming by ~2050, °C (one model, SSP2-4.5)', v => f1(v) + ' °C'], per_capita_kwh: ['Electricity use per person, kWh/yr', v => f0(v)] }[K];
  const vals = feats.map(val).filter(v => v != null);
  const q = d3.scaleQuantile().domain(vals).range(['#fff7bc', '#fee391', '#fec44f', '#fe9929', '#d95f0e', '#993404']);   // single-hue sequential (colorblind safe)
  const draw = () => { const W = svg.clientWidth || 800, H = Math.min(480, W * 0.52); svg.setAttribute('height', H);
    const proj = d3.geoNaturalEarth1().fitSize([W, H], { type: 'Sphere' }), p = d3.geoPath(proj);
    svg.innerHTML = `<path d="${p({ type: 'Sphere' })}" fill="none" stroke="var(--line)"/>` + feats.map((f, i) => { const v = val(f); return `<path data-i="${i}" d="${p(f)}" fill="${v == null ? 'url(#pdots)' : q(v)}" stroke="var(--mut)" stroke-width=".4"/>`; }).join(''); };
  if (!svg._ro2) { svg._ro2 = new ResizeObserver(() => svg._wd()); svg._ro2.observe(svg); } svg._wd = draw; draw();
  svg.onmousemove = e => { const t = e.target.closest('path[data-i]'); if (!t) return hideTip(); const f = feats[t.dataset.i], w = W2[f.id], c = w && byIso[w.iso3];
    showTip(e, `<b>${esc(f.properties.name)}</b><br>` + (c ? `Demand ${f0(c.demand_twh)} TWh (${c.year})<br>Growth ${f1(c.cagr10)}%/yr<br>Carbon ${f0(c.carbon_g_kwh)} g/kWh<br>` : 'No electricity data<br>') + (w ? `Warming ~${f1(w.dT_ann)} °C` : '')); };
  svg.onmouseleave = hideTip;
  const qs = q.quantiles(); $('#w-key').innerHTML = `<span>${esc(labm[0])}:</span>` + q.range().map((c, i) => `<span><i style="background:${c};height:12px;width:16px;border:1px solid var(--line)"></i>${i == 0 ? 'under ' + labm[1](qs[0]) : i == q.range().length - 1 ? labm[1](qs[i - 1]) + '+' : labm[1](qs[i - 1]) + '–' + labm[1](qs[i])}</span>`).join('') + '<span><svg width="16" height="12"><rect width="16" height="12" fill="#888"/><rect width="16" height="12" fill="url(#pdots)"/></svg> no data</span>';
  $('#w-note').innerHTML = K === 'dT' ? '<b>Source:</b> NASA NEX-GDDP-CMIP6, MPI-ESM1-2-HR, mean of 3 sample years around 2050 minus 3 around 2010. One model and few years: screening only.' : '<b>Source:</b> Our World in Data energy dataset (Ember, Energy Institute), latest year per country.';
  if (K === 'dT') { const l = Object.values(W2).filter(w => w.dT_ann != null).sort((a, b) => b.dT_ann - a.dT_ann).slice(0, 10); $('#w-toph').textContent = 'Most projected warming'; bars($('#w-top'), l.map(w => ({ l: w.name, v: w.dT_ann, c: 'var(--oi-verm)' })), null, f1, ' °C'); }
  else { const list = D.world.filter(c => c[K] != null).sort((a, b) => b[K] - a[K]).slice(0, 10); $('#w-toph').textContent = 'Highest: ' + labm[0].split(',')[0]; bars($('#w-top'), list.map(c => ({ l: c.name, v: c[K], c: 'var(--oi-orange)' })), null, K == 'cagr10' ? f1 : f0, K == 'cagr10' ? '%' : ''); }
};
{ const r0 = R.scenarios; R.scenarios = () => { r0(); R.scenarios_world(); }; }
$('#w-q').addEventListener('input', e => { const q = e.target.value.toLowerCase().trim(); const c = q && D.world.find(c => c.name.toLowerCase().startsWith(q)); const w = c && Object.values(D.warming || {}).find(w => w.iso3 === c.iso);
  $('#w-one').innerHTML = c ? `<h3>${esc(c.name)}</h3><table><tr><td>Electricity demand (${c.year})</td><td class="n">${f0(c.demand_twh)} TWh</td></tr><tr><td>Growth, last 10 years</td><td class="n">${f1(c.cagr10)}%/yr</td></tr><tr><td>Use per person</td><td class="n">${f0(c.per_capita_kwh)} kWh</td></tr><tr><td>Carbon intensity</td><td class="n">${f0(c.carbon_g_kwh)} g/kWh</td></tr><tr><td>Fossil share</td><td class="n">${f1(c.fossil_share)}%</td></tr><tr><td>Projected warming ~2050</td><td class="n">${w ? f1(w.dT_ann) + ' °C' : '–'}</td></tr></table>` : (q ? '<p class="note">No match.</p>' : ''); });

// ---------- dispatch helpers ----------
const dayDate = (wy, d) => new Date(Date.UTC(wy, 0, 1 + d));
const fmtDay = (wy, d) => dayDate(wy, d).toLocaleDateString('en-US', { month: 'short', day: 'numeric', timeZone: 'UTC' });
function dispatchLayers(s, a, b) {   // steps a..b-1
  const sl = v => v.slice(a, b), add = (...vs) => sl(vs[0]).map((_, i) => vs.reduce((t, v) => t + v[a + i], 0));
  return [{ k: 'nuclear', v: sl(s.nu) }, { k: 'other', v: sl(s.ot || s.nu.map(() => 0)) }, { k: 'hydro', v: sl(s.hy || s.nu.map(() => 0)) }, { k: 'coal', v: sl(s.co) }, { k: 'gas_cc', v: add(s.ccO, s.ccN) }, { k: 'gas_steam', v: sl(s.st) }, { k: 'wind', v: sl(s.wi) }, { k: 'solar', v: sl(s.s) },
    { k: 'gas_peaker', v: add(s.gtO, s.gtN) }, { k: 'imports', v: sl(s.im || s.nu.map(() => 0)) }, { k: 'battery', v: sl(s.dis) }, { k: 'vpp', v: sl(s.drd) }, { k: 'ee', v: sl(s.ee) }, { k: 'dc', v: sl(s.dc) }, { k: 'unserved', v: sl(s.u) }];
}
const LEG_KEYS = ['nuclear', 'other', 'hydro', 'coal', 'gas_cc', 'gas_steam', 'wind', 'solar', 'gas_peaker', 'imports', 'battery', 'vpp', 'ee', 'dc', 'unserved'];

// ---------- 4 extreme weather ----------
const EVENTS = { uri: { wy: 2021, d: [36, 52], dt: 0, out: 0, wind: 100, sun: 100, dr: 0 }, elliott: { wy: 2022, d: [350, 362], dt: 0, out: 0, wind: 100, sun: 100, dr: 0 },
  heat23: { wy: 2023, d: [210, 250], dt: 0, out: 0, wind: 100, sun: 100, dr: 0 }, pnw21: { wy: 2021, d: [170, 185], dt: 0, out: 0, wind: 100, sun: 100, dr: 0 },
  ca22: { wy: 2022, d: [240, 252], dt: 0, out: 0, wind: 100, sun: 100, dr: 0 },
  drought: { wy: 2023, d: [210, 250], dt: 2, out: 0, wind: 70, sun: 100, dr: 10 } };
// the event list shows every event; each region's most relevant event is chosen by default
const EV_DEFAULT = { TEX: 'uri', CENT: 'uri', MIDW: 'uri', US48: 'uri', CAR: 'elliott', TEN: 'elliott', MIDA: 'elliott', SE: 'elliott', NY: 'elliott', NE: 'elliott', FLA: 'heat23', NW: 'pnw21', CAL: 'ca22', SW: 'heat23' };
let xInit = false;
R.extreme = () => {
  if (!xInit) { xInit = true;
    $('#x-wy').innerHTML = O.years.map(y => `<option>${y}</option>`).join('');
    [['#x-dt', v => v + ' °C'], ['#x-out', v => v + '%'], ['#x-wind', v => v + '%'], ['#x-sun', v => v + '%'], ['#x-dr', v => v + '%'], ['#x-ty', v => String(v)]].forEach(([s, f]) => bindOut($(s), f));
    $('#x-ev').addEventListener('change', applyEvent); $('#x-ev').value = EV_DEFAULT[O.region] || 'uri'; applyEvent();
    ['#x-wy', '#x-d0', '#x-d1'].forEach(s => $(s).addEventListener('input', () => { $('#x-ev').value = 'custom'; showDates(); }));
    $('#x-grid').addEventListener('change', gridNote);
  }
  gridNote();
};
function showDates() { const wy = +$('#x-wy').value; $('#x-dates').textContent = `${fmtDay(wy, +$('#x-d0').value)} to ${fmtDay(wy, +$('#x-d1').value)}, ${wy}` + (O.uri && wy === 2021 && +$('#x-d0').value <= 50 && +$('#x-d1').value >= 40 ? ' · Texas Uri days use estimated demand' : ''); }
function applyEvent() { const e = EVENTS[$('#x-ev').value]; if (!e) return; $('#x-wy').value = e.wy; $('#x-d0').value = e.d[0]; $('#x-d1').value = e.d[1];
  for (const [s, v] of [['#x-dt', e.dt], ['#x-out', e.out], ['#x-wind', e.wind], ['#x-sun', e.sun], ['#x-dr', e.dr]]) { $(s).value = v; $(s).dispatchEvent(new Event('input')); } showDates(); }
function gridNote() { const g = $('#x-grid').value;
  if (g === 'plan' && !LAST) { $('#x-gridnote').textContent = 'No plan yet: solve one on the Capacity optimizer page first.'; return; }
  if (g === 'plan') { $('#x-ty').value = LAST.target_year; $('#x-ty').dispatchEvent(new Event('input')); $('#x-gridnote').textContent = `Plan for ${LAST.target_year}: +${f1((LAST.new_mw.solar + LAST.new_mw.wind) / 1000)} GW solar and wind, +${f1((LAST.new_mw.CCGT + LAST.new_mw.OCGT) / 1000)} GW gas, +${f1(LAST.new_mw.battery_mw / 1000)} GW batteries.`; }
  else $('#x-gridnote').textContent = "EIA-860 fleet with announced retirements applied for the target year; nothing new is built."; }
function stressParams(days) {
  const g = $('#x-grid').value, plan = g === 'plan' && LAST;
  const base = plan ? Object.assign({}, LAST.params) : nowParams();
  return Object.assign(base, { mode: 'dispatch', target_year: +$('#x-ty').value, weather_year: +$('#x-wy').value, days,
    extra_dT: (base.extra_dT || 0) + +$('#x-dt').value, thermal_outage: Math.min(0.9, (+$('#x-out').value + +$('#x-dr').value) / 100),
    wind_mult: +$('#x-wind').value / 100, solar_mult: +$('#x-sun').value / 100, fixed_build: plan ? LAST.build : {}, use_reserve: false });
}
$('#x-run').addEventListener('click', async () => {
  if ($('#x-grid').value === 'plan' && !LAST) { gridNote(); return; }
  clearJobs($('#x-jobs')); const d0 = Math.max(0, Math.min(+$('#x-d0').value, +$('#x-d1').value)), d1 = Math.min(364, Math.max(+$('#x-d0').value, +$('#x-d1').value));
  const p = stressParams([d0, d1]);
  try {
    const r = await job(`Dispatch ${fmtDay(p.weather_year, d0)} to ${fmtDay(p.weather_year, d1)} ${p.weather_year}`, p, $('#x-jobs'));
    const pk = r.peak_gw, fl = r.existing_mw, b = r.new_mw;
    const firm = ((fl.CCGT + fl.OCGT + fl.coal + fl.gas_steam + b.CCGT + b.OCGT) * 0.95 + (fl.nuclear + b.nuclear) * 0.92) * (1 - p.thermal_outage) / 1000;
    const bad = r.unserved_gwh > 0.5;
    $('#x-res').innerHTML = `<div class="card"><h3>Result ${lab('est', 'Model result')}</h3>${kpis([[`${f1(r.unserved_gwh)} GWh`, 'demand that could not be served', bad], [`${f0(r.short_hours)} h`, 'hours with a shortfall', bad], [`${f1(r.max_short_mw / 1000)} GW`, 'largest shortfall at one time', bad], [`${f1(pk)} GW`, 'highest demand in the window'], [`${f1(firm)} GW`, 'thermal and nuclear available after outages']])}
      <p class="callout ${bad ? 'bad' : 'good'}">${bad ? `This grid runs short on ${r.short_days} day(s). Roughly ${f0(r.unserved_gwh * 1000 / Math.max(1, r.short_hours) / 1000)} GW is missing in an average short hour, which is the scale of load shedding operators would order.` : 'This grid serves all demand through the event under these settings. Try more outages, less wind, or more warming to find where it breaks.'}</p>
      ${stackLegend(LEG_KEYS)}<svg id="x-chart" height="320" role="img" aria-label="Dispatch during the event"></svg>
      <p class="src"><b>Units:</b> GW, 3-hour steps. Stack above the dashed demand line is batteries charging or deferred demand coming back. <b>Inputs:</b> observed ${p.weather_year} weather (EIA-930 load shape and solar/wind output), demand scaled to ${p.target_year} (growth ${f1(p.growth * 100)}%/yr, ${CLN[p.climate]}, +${f1(p.extra_dT)} °C stress), fleet from EIA-860. Stress settings are assumptions.</p></div>`;
    const s = r.series, n = s.load.length;
    stackChart($('#x-chart'), dispatchLayers(s, 0, n), s.load, { xlabels: Array.from({ length: n / 8 }, (_, i) => fmtDay(p.weather_year, d0 + i)), tlabel: t => `${fmtDay(p.weather_year, d0 + Math.floor(t / 8))} ${String((t % 8) * 3).padStart(2, '0')}:00` });
  } catch (e) { $('#x-res').innerHTML = `<p class="callout bad">The stress test could not be solved: ${esc(e.message)}</p>`; }
});
$('#x-all').addEventListener('click', async () => {
  if ($('#x-grid').value === 'plan' && !LAST) { gridNote(); return; }
  clearJobs($('#x-jobs')); const rows = [];
  try {
    for (const wy of O.years) { const p = Object.assign(stressParams([0, 364]), { weather_year: wy }); const r = await job(`Full year with ${wy} weather`, p, $('#x-jobs')); rows.push([wy, r]); }
    const eue = d3.mean(rows, r => r[1].unserved_gwh), lole = d3.mean(rows, r => r[1].short_days), yrs = rows.filter(r => r[1].unserved_gwh > 0.5).length;
    $('#x-res').innerHTML = `<div class="card"><h3>Every observed weather year ${lab('est', 'Model result')}</h3>${kpis([[`${f1(eue)} GWh`, 'expected unserved energy per year (EUE), 7-year average', eue > 0.5], [`${f2(lole)}`, 'days with a shortfall per year (LOLE-style)', lole > 0.1], [`${yrs} of ${rows.length}`, 'weather years with any shortfall', yrs > 0]])}
      <div class="scroll"><table><thead><tr><th>Weather year</th><th class="n">Peak GW</th><th class="n">Unserved GWh</th><th class="n">Hours short</th><th class="n">Days short</th><th class="n">Largest shortfall GW</th></tr></thead><tbody>${rows.map(([y, r]) => `<tr><td>${y}${y === 2021 && O.uri ? ' (Uri, Texas demand estimated)' : y === 2023 ? ' (record heat)' : ''}</td><td class="n">${f1(r.peak_gw)}</td><td class="n">${f1(r.unserved_gwh)}</td><td class="n">${f0(r.short_hours)}</td><td class="n">${r.short_days}</td><td class="n">${f1(r.max_short_mw / 1000)}</td></tr>`).join('')}</tbody></table></div>
      <p class="callout">The common planning standard is a loss of load of about 0.1 days a year ("one day in ten years"). Seven observed years are far too few to test that standard properly, so treat this as a screen: a shortfall in any year is a warning, no shortfall is not proof of adequacy.</p>
      <p class="src"><b>Method:</b> full chronological dispatch (2,920 three-hour steps) of the same grid through each weather year, with the stress settings above. LOLE here counts days with any unserved energy.</p></div>`;
  } catch (e) { $('#x-res').innerHTML = `<p class="callout bad">${esc(e.message)}</p>`; }
});

// ---------- 5 optimizer ----------
const FORM = [['#p-ty', 'target_year', v => +v, v => v, v => String(v)], ['#p-wy', 'weather_year', v => +v, v => v], ['#p-cl', 'climate', v => v, v => v], ['#p-dt', 'extra_dT', v => +v, v => v, v => '+' + v + ' °C'],
  ['#p-gr', 'growth', v => v / 100, v => v * 100, v => f2(v) + '%'], ['#p-ll', 'large_load_gw', v => +v, v => v, v => v + ' GW'], ['#p-dcf', 'dc_flex_share', v => v / 100, v => v * 100, v => v + '%'],
  ['#p-cs', 'cost_scenario', v => v, v => v], ['#p-gas', 'gas_price', v => +v, v => v, v => '$' + f2(v)], ['#p-cp', 'carbon_price', v => +v, v => v, v => '$' + v], ['#p-cb', 'carbon_basis', v => v, v => v],
  ['#p-dr', 'discount', v => v / 100, v => v * 100, v => f1(v) + '%'], ['#p-rm', 'reserve_margin', v => v / 100, v => v * 100, v => v + '%'], ['#p-voll', 'voll', v => +v, v => v, v => '$' + f0(v)], ['#p-mode', 'mode', v => v, v => v],
  ['#v-max', 'vpp_max_share', v => v / 100, v => v * 100, v => v + '%'], ['#v-hrs', 'vpp_hours', v => +v, v => v, v => v + ' h'], ['#v-reb', 'vpp_rebound', v => v / 100, v => v * 100, v => v + '%'], ['#v-av', 'vpp_availability', v => v / 100, v => v * 100, v => v + '%'], ['#v-cost', 'vpp_cost_kw_yr', v => +v, v => v, v => '$' + v], ['#p-imp', 'import_price', v => +v, v => v, v => '$' + v]];
const ALLOW = [['solar', 'Solar'], ['wind', 'Wind'], ['CCGT', 'Gas combined cycle'], ['OCGT', 'Gas peaker'], ['nuclear', 'Nuclear (from 2035)'], ['battery', 'Batteries'], ['vpp', 'Virtual power plants'], ['ee', 'Efficiency'], ['imports', 'Imports from neighbours']];
let formInit = false;
function initForm() {
  if (formInit) return; formInit = true;
  $('#p-wy').innerHTML = O.years.map(y => `<option>${y}</option>`).join('');
  $('#p-allow').innerHTML = ALLOW.map(([k, l]) => `<label><input type="checkbox" data-a="${k}">${l}</label>`).join('');
  for (const [s, k, to, from, fmt] of FORM) { const el = $(s); el.value = from(P[k]); if (fmt) bindOut(el, fmt); el.addEventListener('input', () => { P[k] = to(el.value); saveP(); }); }
  $$('#p-allow input').forEach(c => { c.checked = P.allow[c.dataset.a]; c.addEventListener('change', () => { P.allow[c.dataset.a] = c.checked; saveP(); }); });
}
function syncForm() { for (const [s, k, , from] of FORM) { const el = $(s); el.value = from(P[k]); el.dispatchEvent(new Event('input')); } $$('#p-allow input').forEach(c => { c.checked = P.allow[c.dataset.a]; }); }
R.optimizer = () => { initForm(); if (LAST && !$('#p-res').innerHTML) renderPlan(LAST, true); };
R.vpp = () => { initForm(); };
$('#p-reset').addEventListener('click', () => { P = JSON.parse(JSON.stringify(DEF)); saveP(); syncForm(); });
function explain(r) {
  const n = r.new_mw, p = r.params || P, g = (n.CCGT + n.OCGT) / 1000, re = (n.solar + n.wind) / 1000, mix = r.gen_twh, tot = Object.values(mix).reduce((a, b) => a + b, 0);
  const gasShare = (mix.gas_cc + mix.gas_peaker + mix.gas_steam) / tot * 100, cleanShare = (mix.solar + mix.wind + mix.nuclear + (mix.hydro || 0)) / tot * 100;
  const s = [];
  s.push(`For ${r.target_year}, demand peaks at ${f1(r.peak_gw)} GW and totals ${f0(r.energy_twh)} TWh (${f1(p.growth * 100)}% yearly growth from 2025, ${CLN[p.climate]}${p.extra_dT ? `, +${p.extra_dT} °C extra` : ''}${p.large_load_gw ? `, ${p.large_load_gw} GW of new large loads` : ''}).`);
  s.push(`The least-cost plan adds ${f1(re)} GW of solar and wind, ${f1(g)} GW of gas, ${f1(n.nuclear / 1000)} GW of nuclear, ${f1(n.battery_mw / 1000)} GW of batteries (${f1(n.battery_mwh / 1000)} GWh) and enrols ${f1(n.vpp / 1000)} GW of virtual power plants${r.ee_share > 0.001 ? `, and cuts ${f0(r.ee_share * 100)}% of temperature-driven demand with efficiency` : ''}.`);
  s.push(`Gas supplies ${f0(gasShare)}% of electricity and solar, wind, nuclear and hydro ${f0(cleanShare)}%${mix.imports > 0.05 ? `; ${f1(mix.imports)} TWh is imported from neighbouring regions` : ''}. The yearly cost of new building, fuel and operation is $${f1(r.cost_busd.total_excl_carbon)} billion; lifecycle emissions are ${f0(r.emissions_mt.lifecycle)} Mt CO₂e a year.`);
  if (p.carbon_price > 0) s.push(`A carbon price of $${p.carbon_price}/t on ${p.carbon_basis === 'lifecycle' ? 'lifecycle' : 'smokestack'} emissions shifts the choice toward low-carbon supply.`);
  else s.push(`With no carbon price and gas at $${f2(p.gas_price)}/MMBtu, running existing gas plants is cheaper than building new solar or wind for energy alone; new builds are driven mainly by the ${f0(p.reserve_margin * 100)}% reserve margin on the tightest hours.`);
  if (r.unserved_gwh > 0.5) s.push(`The plan leaves ${f1(r.unserved_gwh)} GWh unserved because building more costs more than the $${f0(p.voll)}/MWh value of lost load.`);
  if ((p.region || O.region) === 'US48') s.push('The Lower 48 is treated as one copper plate: power moves freely between regions, so this is a lower bound on cost and an upper bound on how well regions can share resources.');
  if (r.mode === 'plan') s.push(`It was solved on ${r.days} representative days, including the year's most demanding days. Check it against every day of the year and other weather years before relying on it.`);
  return s.join(' ');
}
function capChart(r) {
  const e = r.existing_mw, n = r.new_mw;
  const rows = [['solar', e.solar, n.solar], ['wind', e.wind, n.wind], ['gas_cc', e.CCGT, n.CCGT], ['gas_peaker', e.OCGT, n.OCGT], ['gas_steam', e.gas_steam, 0], ['coal', e.coal, 0], ['nuclear', e.nuclear, n.nuclear], ['hydro', e.hydro || 0, 0], ['battery', e.bat_P, n.battery_mw], ['vpp', 0, n.vpp]].filter(x => x[1] + x[2] > 0);
  const mx = Math.max(1, ...rows.map(r => r[1] + r[2]));
  return `<div class="legend"><span><svg width="16" height="12"><rect width="16" height="12" fill="#888"/></svg>Existing in ${r.target_year} (solid)</span><span><svg width="16" height="12"><rect width="16" height="12" fill="#888"/><rect width="16" height="12" fill="url(#pnew)"/></svg>New (striped)</span></div><div class="rows">` +
    rows.map(([k, a, b]) => `<div class="row"><span>${swatch(k, 12)}${TECH[k].l}</span><span class="stackbar" style="background:var(--bg2)"><i style="width:${a / mx * 100}%;background:${TECH[k].c}"></i><i style="width:${b / mx * 100}%;background:${TECH[k].c};background-image:repeating-linear-gradient(45deg,rgba(255,255,255,.7) 0 3px,transparent 3px 7px)"></i></span><span class="v">${f1(a / 1000)}${b > 1 ? ` +${f1(b / 1000)}` : ''}</span></div>`).join('') + '</div>';
}
function renderPlan(r, restored) {
  const p = r.params || P, c = r.cost_busd, mix = r.gen_twh;
  const repInfo = r.mode === 'plan' ? O.rep_days[String(r.weather_year)] : null;
  $('#p-res').innerHTML = `<div class="card"><h3>${restored ? 'Your last plan' : 'Your plan'}: ${esc(REG_NAME(p.region || O.region))}, ${r.target_year}, ${esc(CLN[p.climate])}, ${r.weather_year} weather ${lab('est', 'Model result')}</h3>
  ${kpis([[`$${f1(c.total_excl_carbon)}B`, 'yearly cost: new capacity, efficiency, fuel, operation', false, 'excludes fixed costs of existing plants'], [`$${f0(r.capex_busd)}B`, 'up-front construction'], [`${f0(r.emissions_mt.lifecycle)} Mt`, 'CO₂e a year, lifecycle', false, `${f0(r.emissions_mt.direct)} Mt at smokestacks`],
    [`${f1(r.unserved_gwh)} GWh`, 'unserved energy in this weather year', r.unserved_gwh > 0.5], [`${f1(r.peak_gw)} GW`, 'peak demand'], [`$${f1(r.avg_price_usd_mwh)}/MWh`, 'average marginal energy cost', false, 'shadow price of the balance constraint'], [`${f1(r.curtail_twh)} TWh`, 'solar and wind curtailed'], [`$${f1(c.carbon_charge)}B`, 'carbon charge (not in yearly cost)']])}
  <div class="cols" style="margin-top:18px"><div><h3>Capacity, GW</h3>${capChart(r)}<p class="src"><b>Source:</b> existing fleet EIA-860 (PUDL) with announced retirements and a 60-year limit for fossil units; new builds chosen by the optimizer at NREL ATB 2024 ${esc(p.cost_scenario)} costs (2024 $, before tax credits).</p></div>
  <div><h3>Where the electricity comes from, TWh/yr</h3><div class="rows" id="p-mix"></div><p class="src"><b>Units:</b> TWh per year, weighted to a full year.</p></div></div>
  <h3 style="margin-top:18px">Hour by hour</h3><div class="tabs2" id="p-days" role="group" aria-label="Day to show"></div>${stackLegend(LEG_KEYS)}<svg id="p-disp" height="300" role="img" aria-label="Dispatch chart"></svg>
  <div class="ai" style="margin-top:18px"><h3>Why this answer</h3><output>${esc(explain(r))}</output><p class="note" style="margin-top:10px">Written from the solved numbers by a fixed template; no AI service is called and nothing is invented.</p></div>
  <p style="display:flex;gap:10px;flex-wrap:wrap;margin-top:16px"><button class="btn alt" id="p-check">Check this plan against every day of ${r.weather_year} and all 7 weather years</button><a class="btn alt" href="#extreme" id="p-stress">Stress-test it in extreme weather →</a></p><div class="jobs" id="p-cjobs"></div><div id="p-check-res"></div></div>`;
  bars($('#p-mix'), [['solar', mix.solar], ['wind', mix.wind], ['nuclear', mix.nuclear], ['gas_cc', mix.gas_cc], ['gas_peaker', mix.gas_peaker], ['gas_steam', mix.gas_steam], ['coal', mix.coal], ['hydro', mix.hydro || 0], ['imports', mix.imports || 0], ['other', mix.other_fixed || 0], ['battery', mix.battery_out], ['vpp', mix.flexible_demand]].filter(x => x[1] > 0.05).map(([k, v]) => ({ k, l: TECH[k].l, v })).sort((a, b) => b.v - a.v), null, f0);
  if (!r.series) { $('#p-disp').outerHTML = '<p class="note">Solve again to see the hour-by-hour chart.</p>'; } else {
    const days = repInfo ? repInfo.map((d, i) => ({ i, l: `${fmtDay(r.weather_year, d.day)}${d.kind !== 'typical' ? ' · ' + d.kind : ` · ×${d.weight}`}` })) : Array.from({ length: 52 }, (_, w) => ({ i: w * 7, l: `Week of ${fmtDay(r.weather_year, w * 7)}`, wk: 1 }));
    let sel = repInfo ? repInfo.findIndex(d => d.kind === 'highest demand') : 32; if (sel < 0) sel = 0;
    const show = () => { const d = days[sel], a = d.i * 8, b = d.wk ? a + 56 : a + 8; $$('#p-days button').forEach((x, j) => x.setAttribute('aria-pressed', String(j === sel)));
      stackChart($('#p-disp'), dispatchLayers(r.series, a, b), r.series.load.slice(a, b), { xlabels: d.wk ? Array.from({ length: 7 }, (_, k) => fmtDay(r.weather_year, d.i + k)) : ['00:00', '03:00', '06:00', '09:00', '12:00', '15:00', '18:00', '21:00'], tlabel: t => d.wk ? `${fmtDay(r.weather_year, d.i + Math.floor(t / 8))} ${String((t % 8) * 3).padStart(2, '0')}:00` : `${String(t * 3).padStart(2, '0')}:00` }); };
    $('#p-days').innerHTML = days.map((d, j) => `<button data-j="${j}">${esc(d.l)}</button>`).join(''); $('#p-days').onclick = e => { const b = e.target.closest('button'); if (b) { sel = +b.dataset.j; show(); } }; show();
  }
  $('#p-check').onclick = () => checkPlan(r);
  $('#p-dl').disabled = false; $('#p-dl').onclick = () => { const blob = new Blob([JSON.stringify({ tool: 'ClimateGrid AI v0.4', generated: new Date().toISOString(), params: r.params, result: Object.assign({}, r, { series: undefined }) }, null, 1)], { type: 'application/json' }); const a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = `climategrid-plan-${p.region || O.region}-${r.target_year}.json`; a.click(); };
}
async function checkPlan(r) {
  const el = $('#p-cjobs'); clearJobs(el); const out = [];
  try {
    for (const wy of O.years) { const q = await job(`Full year, ${wy} weather`, Object.assign({}, r.params, { mode: 'dispatch', weather_year: wy, days: [0, 364], fixed_build: r.build }), el); out.push([wy, q]); }
    const own = out.find(o => o[0] === r.weather_year)[1], bad = out.filter(o => o[1].unserved_gwh > 0.5);
    $('#p-check-res').innerHTML = `<div class="callout ${bad.length ? 'bad' : 'good'}">${bad.length ? `Shortfalls appear in ${bad.length} of ${out.length} weather years (${bad.map(b => `${b[0]}: ${f1(b[1].unserved_gwh)} GWh`).join(', ')}). A plan solved on one year's weather is not automatically reliable in another; raise the reserve margin, allow more firm capacity, or solve on the harder weather year.` : `No shortfall in any of the ${out.length} observed weather years when this plan is run through every 3-hour step.`} In its own weather year, full-year operating cost is $${f1(own.cost_busd.operating)}B versus $${f1(r.cost_busd.operating)}B estimated from representative days.</div>`;
  } catch (e) { $('#p-check-res').innerHTML = `<p class="callout bad">${esc(e.message)}</p>`; }
}
$('#p-run').addEventListener('click', async () => {
  clearJobs($('#p-jobs')); $('#p-run').disabled = true;
  try { const r = await job(`Plan ${P.target_year} (${P.mode === 'plan' ? 'representative days' : 'all 365 days'})`, nowParams(), $('#p-jobs')); saveLast(r); renderPlan(r); }
  catch (e) { $('#p-res').innerHTML = `<p class="callout bad">The optimizer could not find a solution: ${esc(e.message)}. Try allowing more technologies or a lower reserve margin.</p>`; }
  finally { $('#p-run').disabled = false; }
});
const STRATS = [['Conventional', 'Plans with past weather and supply only, then faces the warmer climate.'], ['Climate-aware', 'Plans with the climate-adjusted demand, supply only.'], ['+ Flexible demand', 'Also uses efficiency, virtual power plants and flexible data centers.'], ['+ Full carbon accounting', 'Same as 3, plus $190/t on lifecycle emissions (US EPA 2023).']];
$('#p-cmp').addEventListener('click', async () => {
  const el = $('#p-jobs'); clearJobs(el); const base = nowParams({ mode: 'plan' }), noflex = { vpp: false, ee: false };
  const defs = [Object.assign({}, base, { climate: 'none', extra_dT: 0, allow: Object.assign({}, base.allow, noflex), dc_flex_share: 0 }), Object.assign({}, base, { allow: Object.assign({}, base.allow, noflex), dc_flex_share: 0 }), Object.assign({}, base, { allow: Object.assign({}, base.allow, { vpp: true, ee: true }) }), Object.assign({}, base, { allow: Object.assign({}, base.allow, { vpp: true, ee: true }), carbon_price: 190, carbon_basis: 'lifecycle' })];
  try {
    const plans = [], checks = [];
    for (let i = 0; i < 4; i++) plans.push(await job(`${i + 1}. ${STRATS[i][0]}: plan`, defs[i], el));
    for (let i = 0; i < 4; i++) checks.push(await job(`${i + 1}. ${STRATS[i][0]}: full year in the warmer climate`, Object.assign({}, base, { allow: defs[i].allow, dc_flex_share: defs[i].dc_flex_share, carbon_price: 0, mode: 'dispatch', days: [0, 364], fixed_build: plans[i].build }), el));
    const rows = [['Yearly cost, $B (full-year check)', i => checks[i].cost_busd.total_excl_carbon, f1], ['Up-front build, $B', i => plans[i].capex_busd, f0], ['Lifecycle CO₂e, Mt/yr', i => checks[i].emissions_mt.lifecycle, f0], ['Unserved energy, GWh', i => checks[i].unserved_gwh, f1], ['New gas, GW', i => (plans[i].new_mw.CCGT + plans[i].new_mw.OCGT) / 1000, f1], ['New solar + wind, GW', i => (plans[i].new_mw.solar + plans[i].new_mw.wind) / 1000, f1], ['New batteries, GW', i => plans[i].new_mw.battery_mw / 1000, f1], ['Virtual power plants, GW', i => plans[i].new_mw.vpp / 1000, f1]];
    $('#p-cmpres').innerHTML = `<div class="card"><h3>Four planning strategies, ${base.target_year} ${lab('est', 'Model result')}</h3><div class="scroll"><table><thead><tr><th></th>${STRATS.map((s, i) => `<th class="n" title="${esc(s[1])}">${i + 1}. ${esc(s[0])}</th>`).join('')}</tr></thead><tbody>${rows.map(([l, g, f]) => `<tr><td>${l}</td>${[0, 1, 2, 3].map(i => `<td class="n">${f(g(i))}</td>`).join('')}</tr>`).join('')}</tbody></table></div>
      <p class="src">${STRATS.map((s, i) => `<b>${i + 1}.</b> ${esc(s[1])}`).join(' ')} Every plan is then run through all 365 days of ${base.weather_year} weather in ${esc(CLN[base.climate])} with no carbon charge, so costs and reliability are compared on the same basis.</p></div>`;
  } catch (e) { $('#p-cmpres').innerHTML = `<p class="callout bad">${esc(e.message)}</p>`; }
});
$('#p-par').addEventListener('click', async () => {
  const el = $('#p-jobs'); clearJobs(el); const pts = [];
  try {
    for (const cp of [0, 25, 50, 100, 150, 190, 250, 300]) { const r = await job(`Carbon price $${cp}/t (lifecycle)`, nowParams({ mode: 'plan', carbon_price: cp, carbon_basis: 'lifecycle' }), el); pts.push([r.emissions_mt.lifecycle, r.cost_busd.total_excl_carbon, cp]); }
    $('#p-parres').innerHTML = `<div class="card"><h3>Cost versus lifecycle carbon ${lab('est', 'Model result')}</h3><p class="note">Each point is a new least-cost plan under a higher carbon price; labels give the price in $/t. Moving left costs more per tonne avoided as the curve steepens.</p><svg id="p-parsvg" height="320" role="img" aria-label="Cost vs carbon"></svg><p class="src"><b>Units:</b> x = Mt CO₂e/yr lifecycle; y = $ billion a year excluding the carbon charge. Same scenario as your settings.</p></div>`;
    pts.sort((a, b) => a[0] - b[0]);
    line($('#p-parsvg'), [{ pts: pts.map(p => [p[0], p[1]]), c: 'var(--oi-green)', w: 2.5, dots: true, r: 5 }], { ylab: '$ billion / yr', xfmt: t => t + ' Mt', ann: (x, y) => pts.map(p => `<text x="${x(p[0]) + 7}" y="${y(p[1]) - 7}" style="fill:var(--ink);font-weight:700">$${p[2]}</text>`).join('') });
  } catch (e) { $('#p-parres').innerHTML = `<p class="callout bad">${esc(e.message)}</p>`; }
});

// ---------- 6 virtual power plants ----------
$('#v-run').addEventListener('click', async () => {
  const el = $('#v-jobs'); clearJobs(el); const base = nowParams({ mode: 'plan' });
  try {
    const w = await job('Plan with virtual power plants', Object.assign({}, base, { allow: Object.assign({}, base.allow, { vpp: true }) }), el);
    const wo = await job('Plan without them', Object.assign({}, base, { allow: Object.assign({}, base.allow, { vpp: false }), dc_flex_share: 0 }), el);
    const chk = await job('Full-year check of the VPP plan', Object.assign({}, base, { mode: 'dispatch', days: [0, 364], fixed_build: w.build }), el);
    const d = k => (wo.new_mw[k] - w.new_mw[k]) / 1000, vppGW = w.new_mw.vpp / 1000;
    const progCost = w.new_mw.vpp * base.vpp_cost_kw_yr * 1000 / 1e9, saving = wo.cost_busd.total_excl_carbon - w.cost_busd.total_excl_carbon;
    const rep = O.rep_days[String(w.weather_year)], pk = Math.max(0, rep.findIndex(x => x.kind === 'highest demand')), a = pk * 8, s = w.series;
    $('#v-res').innerHTML = `<div class="card"><h3>What the VPP is worth in ${w.target_year} ${lab('est', 'Model result')}</h3>
      ${kpis([[`${f1(vppGW)} GW`, 'VPP the optimizer chose to enrol', false, `of ${f1(base.vpp_max_share * w.peak_gw)} GW allowed`], [`${f1(d('CCGT') + d('OCGT'))} GW`, 'new gas plants avoided'], [`${f1(d('battery_mw'))} GW`, 'new batteries avoided'], [usd(wo.capex_busd - w.capex_busd, f1, 'B'), 'up-front construction avoided'], [`$${f2(progCost)}B`, 'yearly VPP program cost'], [usd(saving, f2, 'B'), 'net yearly system saving after program cost', saving < 0], [`${f1(w.gen_twh.flexible_demand)} TWh`, 'energy shifted per year'], [`${f1(chk.unserved_gwh)} GWh`, 'unserved in full-year check', chk.unserved_gwh > 0.5]])}
      <p class="callout">${vppGW < 0.05 ? 'At these settings the VPP is not worth enrolling: other options are cheaper.' : `Each kW of VPP replaces about ${f2((d('CCGT') + d('OCGT') + d('battery_mw')) / Math.max(vppGW, 1e-6))} kW of new gas and batteries. It is limited to ${base.vpp_hours} hours a day, only ${f0(base.vpp_availability * 100)}% of enrolled load responds, and ${f0(base.vpp_rebound * 100)}% of the energy comes back later the same day, so it cannot replace generation one for one.`}</p>
      <h3>Highest-demand day: demand before and after the VPP</h3><div class="legend"><span><svg width="26" height="8"><line x1="0" y1="4" x2="26" y2="4" stroke="var(--oi-grey)" stroke-width="2" stroke-dasharray="6 3"/></svg>Demand without VPP (dashed)</span><span><svg width="26" height="8"><line x1="0" y1="4" x2="26" y2="4" stroke="var(--oi-green)" stroke-width="3"/></svg>Demand served after VPP (solid)</span></div>
      <svg id="v-chart" height="260" role="img" aria-label="VPP effect on peak day"></svg>
      <p class="src"><b>Units:</b> GW, 3-hour steps, ${fmtDay(w.weather_year, rep[pk].day)} weather. Rebound shows as higher demand at other hours. <b>Program cost and participation:</b> assumptions you set above; costs for avoided plants from NREL ATB 2024.</p></div>`;
    const L = s.load.slice(a, a + 8), after = L.map((v, i) => v - s.drd[a + i] + s.dru[a + i]);
    line($('#v-chart'), [{ pts: L.map((v, i) => [i * 3, v / 1000]), c: 'var(--oi-grey)', dash: '6 3' }, { pts: after.map((v, i) => [i * 3, v / 1000]), c: 'var(--oi-green)', w: 3, dots: true }], { ylab: 'GW', xfmt: t => String(t).padStart(2, '0') + ':00' });
  } catch (e) { $('#v-res').innerHTML = `<p class="callout bad">${esc(e.message)}</p>`; }
});
function quickCalc() {
  const mw = +$('#a-mw').value || 0, alt = $('#a-alt').value, k = +$('#a-def').value || 0, r = P.discount, c = O.cost[P.cost_scenario], y = '2030';
  const crf = n => r / (1 - Math.pow(1 + r, -n));
  const capex = alt === 'battery' ? (c.bat_P.capex_kw[y] + 4 * c.bat_E.capex_kwh[y]) : c[alt].capex_kw[y];
  const fixed = alt === 'battery' ? capex * crf(15) + c.bat_P.fom_kw_yr[y] + 4 * c.bat_E.fom_kwh_yr[y] : capex * crf(30) + c[alt].fom_kw_yr[y];
  const C = mw * 1000 * capex, prog = mw * 1000 * P.vpp_cost_kw_yr / P.vpp_availability, pvD = k > 0 ? C * (1 - 1 / Math.pow(1 + r, k)) : C;
  $('#a-out').innerHTML = kpis([[`$${f0(C / 1e6)}M`, 'construction cost you would otherwise pay'], [`$${f0(pvD / 1e6)}M`, k > 0 ? `value today of delaying it ${k} years` : 'avoided outright'], [`$${f0(mw * 1000 * fixed / 1e6)}M`, 'yearly cost of owning it (capital + upkeep)'], [`$${f0(prog / 1e6)}M`, 'yearly VPP cost for the same firm MW'], [usd((mw * 1000 * fixed - prog) / 1e6, f0, 'M'), 'net yearly saving', mw * 1000 * fixed - prog < 0]]);
  $('#a-note').innerHTML = `<b>Source:</b> NREL ATB 2024 ${esc(P.cost_scenario)}, 2030 costs (2024 $), ${f1(r * 100)}% discount rate. VPP cost uses your program cost divided by the response rate, because only responding customers count as firm. Screening arithmetic only; the optimizer result above is the better estimate.`;
}
['#a-mw', '#a-alt', '#a-def'].forEach(s => $(s).addEventListener('input', quickCalc));
{ const v0 = R.vpp; R.vpp = () => { v0(); quickCalc(); }; }

// ---------- 7 investment risk ----------
let cfCache = null;
function obsCF() { if (cfCache) return cfCache; const out = {}; for (const k of ['solar', 'wind']) { let s = 0, n = 0; for (const y of O.years) { const a = O.series[y][k]; for (const v of a) { s += v; n++; } } out[k] = s / n / 1000; } return (cfCache = out); }
function npvModel(o) {
  const c = O.cost[P.cost_scenario], yk = String(Math.min(2050, Math.max(2025, o.year))), it = (tab) => { const ks = Object.keys(tab).map(Number).sort((a, b) => a - b); const y = Math.min(Math.max(o.year, ks[0]), ks[ks.length - 1]); for (let i = 1; i < ks.length; i++) if (y <= ks[i]) return tab[ks[i - 1]] + (tab[ks[i]] - tab[ks[i - 1]]) * (y - ks[i - 1]) / (ks[i] - ks[i - 1]); return tab[ks[0]]; };
  const A = o.asset, cf0 = obsCF(), dTm = o.cl === 'none' ? new Array(12).fill(0) : O.cmip6_dT_month[o.cl];
  let capex, fom, vom = 0, hr = 0, life = 30, cf, direct = 0;
  if (A === 'battery') { capex = it(c.bat_P.capex_kw) + 4 * it(c.bat_E.capex_kwh); fom = it(c.bat_P.fom_kw_yr) + 4 * it(c.bat_E.fom_kwh_yr); life = 15; }
  else { capex = it(c[A].capex_kw); fom = it(c[A].fom_kw_yr); if (c[A].vom_mwh) vom = it(c[A].vom_mwh); if (c[A].heat_rate) hr = it(c[A].heat_rate); }
  capex *= o.capexMult; const gas = P.gas_price + o.gasAdd;
  if (A === 'solar') cf = cf0.solar; else if (A === 'wind') cf = cf0.wind; else if (A === 'CCGT') cf = o.cfGas.CCGT; else if (A === 'OCGT') cf = o.cfGas.OCGT; else cf = 4 * 365 * 0.85 / 8760;
  cf *= o.cfMult; direct = 0.05306 * hr;
  const flows = [-capex * o.mw * 1000]; let dMWh = 0, dCost = capex * o.mw * 1000;
  for (let t = 1; t <= life; t++) {
    const yr = o.year + t - 1, sumDT = (dTm[5] + dTm[6] + dTm[7]) / 3 * (yr - 2020) / 40 + o.extraDT;
    let loss = 0; if (A === 'solar') loss = 0.004 * Math.max(0, sumDT) * 0.4; if (A === 'CCGT' || A === 'OCGT') loss = 0.007 * Math.max(0, sumDT) * 0.33;   // share of output in hot months
    const mwh = o.mw * 8760 * cf * (1 - loss) * (A === 'solar' || A === 'wind' ? Math.pow(1 - 0.005, t - 1) : 1);   // 0.5%/yr degradation (assumption)
    const cp = yr >= 2035 ? o.cp : 0;
    const rev = mwh * o.price + o.mw * 1000 * o.capPay, cost = o.mw * 1000 * fom + mwh * (vom + gas * hr + cp * direct);
    const f = rev - cost; flows.push(f); const df = Math.pow(1 + o.r, -t); dMWh += mwh * df; dCost += (cost) * df;
  }
  const npv = flows.reduce((a, f, t) => a + f * Math.pow(1 + o.r, -t), 0);
  let cum = 0, pay = null; flows.forEach((f, t) => { cum += f; if (pay == null && t > 0 && cum >= 0) pay = t; });
  return { npv, flows, lcoe: dCost / dMWh, pay, life, cf, capex };
}
function invOpts() {
  const a = $('#i-asset').value;
  const cfGas = { CCGT: 0.55, OCGT: 0.08 };
  if (LAST) { const e = LAST.existing_mw, n = LAST.new_mw; cfGas.CCGT = LAST.gen_twh.gas_cc * 1e6 / ((e.CCGT + n.CCGT) * 8760) || 0.55; cfGas.OCGT = LAST.gen_twh.gas_peaker * 1e6 / ((e.OCGT + n.OCGT) * 8760) || 0.08; }
  return { asset: a, mw: +$('#i-mw').value || 100, year: +$('#i-yr').value, price: +$('#i-price').value, capPay: +$('#i-capp').value, cl: $('#i-cl').value, cp: +$('#i-cp').value, r: +$('#i-dr').value / 100, capexMult: 1, cfMult: 1, gasAdd: 0, extraDT: 0, cfGas };
}
R.investment = () => {
  const o = invOpts(), m = npvModel(o);
  $('#i-pricehint').textContent = (o.asset === 'battery' ? 'For a battery: the average price spread it earns per MWh discharged. ' : '') + (LAST ? `Your last optimizer plan's average marginal energy cost: $${f1(LAST.avg_price_usd_mwh)}/MWh (energy only, no scarcity pricing).` : 'Run the optimizer to see a model-based energy price for comparison.');
  const sens = [['Energy price ±20%', { price: o.price * 0.8 }, { price: o.price * 1.2 }], ['Construction cost ±20%', { capexMult: 1.2 }, { capexMult: 0.8 }], ['Output ±10%', { cfMult: 0.9 }, { cfMult: 1.1 }], ['Gas price ±$1/MMBtu', { gasAdd: 1 }, { gasAdd: -1 }], ['Carbon price $190 vs $0 from 2035', { cp: 190 }, { cp: 0 }], ['Extra warming +2 °C vs none', { extraDT: 2 }, { extraDT: 0, cl: 'none' }], ['Discount rate ±2 points', { r: o.r + 0.02 }, { r: Math.max(0.01, o.r - 0.02) }]]
    .map(([l, lo, hi]) => [l, npvModel(Object.assign({}, o, lo)).npv - m.npv, npvModel(Object.assign({}, o, hi)).npv - m.npv]);
  const stress = npvModel(Object.assign({}, o, { cp: 190, price: o.price * 0.8 })).npv;
  const mx = Math.max(...sens.flatMap(s => [Math.abs(s[1]), Math.abs(s[2])]), 1);
  $('#i-res').innerHTML = `<div class="card"><h3>Cash flow ${lab('est', 'Model result')} ${lab('asm')}</h3>${kpis([[usd(m.npv / 1e6, f0, 'M'), 'net present value', m.npv < 0], [`$${f1(m.lcoe)}/MWh`, 'levelized cost of energy'], [m.pay ? m.pay + ' yrs' : 'never', 'simple payback', !m.pay], [`${f1(m.cf * 100)}%`, 'capacity factor used'], [`$${f0(m.capex)}/kW`, 'construction cost (ATB)'], [usd(stress / 1e6, f0, 'M'), 'NPV if carbon is $190/t from 2035 and prices fall 20%', stress < 0]])}
    <p class="callout ${stress < 0 && m.npv > 0 ? 'bad' : ''}">${stress < 0 && m.npv > 0 ? 'Stranded-asset risk: profitable under your assumptions, but loses money if carbon is priced and wholesale prices fall. ' : ''}${o.asset === 'solar' ? 'Hotter summers cut solar output by about 0.4% per °C during hot months (panel temperature coefficient).' : o.asset === 'CCGT' || o.asset === 'OCGT' ? 'Hotter air derates gas turbines by about 0.7% per °C in hot months, exactly when power is worth most.' : o.asset === 'wind' ? 'Climate effects on US wind speeds are uncertain in the literature and are not modelled here.' : 'Battery revenue depends on daily price spreads, which grow with more solar; this screen uses one cycle a day.'}</p>
    <h3>Yearly cash flow</h3><svg id="i-cf" height="240" role="img" aria-label="Cash flow by year"></svg><p class="src"><b>Units:</b> $ million per year (2024 $); bars = yearly net cash, line = cumulative. Year 0 is construction.</p>
    <h3 style="margin-top:16px">What moves the NPV most</h3><div class="legend"><span><i style="background:var(--oi-verm)"></i>Downside case</span><span><i style="background:var(--oi-blue)"></i>Upside case</span></div>
    <div class="rows">${sens.map(([l, a, b]) => `<div class="row" style="grid-template-columns:minmax(0,13em) minmax(0,1fr) minmax(0,9em)"><span>${esc(l)}</span><span style="position:relative;height:16px;background:var(--bg2);border-radius:4px"><i style="position:absolute;top:0;bottom:0;left:${50 + Math.min(0, Math.min(a, b)) / mx * 50}%;width:${Math.abs(Math.min(0, Math.min(a, b))) / mx * 50}%;background:var(--oi-verm)"></i><i style="position:absolute;top:0;bottom:0;left:50%;width:${Math.max(0, Math.max(a, b)) / mx * 50}%;background:var(--oi-blue)"></i><i style="position:absolute;left:50%;top:-2px;bottom:-2px;width:2px;background:var(--ink)"></i></span><span class="v">${f0(Math.min(a, b) / 1e6)} / +${f0(Math.max(a, b) / 1e6)}M</span></div>`).join('')}</div>
    <p class="src"><b>Inputs:</b> NREL ATB 2024 ${esc(P.cost_scenario)} costs for the online year; solar and wind output from ${esc(RN())} capacity factors 2019-2025 (EIA-930/EIA-860; see data-quality notes on the Data sources page); gas plant output ${LAST ? 'from your last optimizer plan' : 'assumed (55% combined cycle, 8% peaker)'}; gas price $${f2(P.gas_price)}/MMBtu from the optimizer page; 0.5%/yr solar and wind degradation (assumption). Taxes, tax credits, financing structure and curtailment risk are not modelled. Screening only.</p></div>`;
  let cum = 0; const cp = m.flows.map((f, t) => { cum += f; return [t, cum / 1e6]; });
  line($('#i-cf'), [{ pts: cp, c: 'var(--oi-blue)', w: 2.5, label: 'cumulative' }], { ylab: '$M', xfmt: t => 'yr ' + t, r: 80, y0: Math.min(0, ...m.flows.map(f => f / 1e6), ...cp.map(p => p[1])), y1: Math.max(0, ...m.flows.map(f => f / 1e6), ...cp.map(p => p[1])), ann: (x, y) => m.flows.map((f, t) => `<rect x="${x(t) - 3}" y="${Math.min(y(0), y(f / 1e6))}" width="6" height="${Math.abs(y(f / 1e6) - y(0))}" fill="${f < 0 ? 'var(--oi-verm)' : 'var(--oi-green)'}"/>`).join('') + `<line x1="${x(0)}" x2="${x(m.life)}" y1="${y(0)}" y2="${y(0)}" stroke="var(--ink)"/>` });
};
[['#i-yr', v => String(v)], ['#i-price', v => '$' + v], ['#i-capp', v => '$' + v], ['#i-cp', v => '$' + v], ['#i-dr', v => f1(v) + '%']].forEach(([s, f]) => bindOut($(s), f));
['#i-asset', '#i-mw', '#i-yr', '#i-price', '#i-capp', '#i-cl', '#i-cp', '#i-dr'].forEach(s => $(s).addEventListener('input', () => R.investment()));

// ---------- 8 avoided emissions ----------
$('#e-run').addEventListener('click', async () => {
  const el = $('#e-jobs'); clearJobs(el); const tech = $('#e-tech').value, out = [];
  try {
    for (const y of [2030, 2035, 2040, 2050]) {
      const base = nowParams({ mode: 'plan', target_year: y, weather_year: 2025 });
      const plan = await job(`${y}: least-cost grid`, base, el);
      const fb = Object.assign({}, plan.build), add = Object.assign({}, fb);
      if (tech === 'batP') { add.batP += 1000; add.batE += 4000; } else add[tech] += 1000;
      const dp = Object.assign({}, base, { mode: 'dispatch', days: [0, 364], carbon_price: P.carbon_price });
      const a = await job(`${y}: full year without the project`, Object.assign({}, dp, { fixed_build: fb }), el);
      const b = await job(`${y}: full year with the project`, Object.assign({}, dp, { fixed_build: add }), el);
      const g = tech === 'solar' ? (b.gen_twh.solar - a.gen_twh.solar) : tech === 'wind' ? (b.gen_twh.wind - a.gen_twh.wind) : null;
      out.push({ y, dDir: a.emissions_mt.direct - b.emissions_mt.direct, dLife: a.emissions_mt.lifecycle - b.emissions_mt.lifecycle, g, ue: a.unserved_gwh - b.unserved_gwh, gasShare: (a.gen_twh.gas_cc + a.gen_twh.gas_peaker + a.gen_twh.gas_steam) / Object.values(a.gen_twh).reduce((s, v) => s + v, 0) * 100 });
    }
    const per = tech === 'solar' || tech === 'wind';
    $('#e-res').innerHTML = `<div class="scroll" style="margin-top:12px"><table><thead><tr><th>Year</th><th class="n">${per ? 'Project output, GWh/yr' : ''}</th><th class="n">Avoided at smokestacks, ${per ? 'kg/MWh' : 'kt/yr per GW'}</th><th class="n">Avoided over lifecycle, ${per ? 'kg/MWh' : 'kt/yr per GW'}</th><th class="n">Gas share of grid</th></tr></thead><tbody>${out.map(o => `<tr><td>${o.y}</td><td class="n">${per ? f0(o.g * 1000) : ''}</td><td class="n">${per ? f0(o.dDir * 1e6 / (o.g * 1e6) * 1000) : f0(o.dDir * 1000)}</td><td class="n">${per ? f0(o.dLife * 1e6 / (o.g * 1e6) * 1000) : f0(o.dLife * 1000)}</td><td class="n">${f0(o.gasShare)}%</td></tr>`).join('')}</tbody></table></div>
      <p class="callout">${per ? `The avoided factor changes from year to year because the grid it joins changes. A single historical factor applied for 30 years would mislead.` : `Storage and VPPs do not generate; they shift energy. They can raise emissions when they charge from fossil plants and discharge in place of cleaner ones, so the result can be negative.`} Lifecycle figures subtract the project's own manufacturing and supply-chain emissions where the model includes them.</p>`;
  } catch (e) { $('#e-res').innerHTML = `<p class="callout bad">${esc(e.message)}</p>`; }
});
R.emissions = () => {
  const hr = O.existing_heat_rate, lca = [[`Coal (${RNC()} fleet)`, 97.2 * hr.coal], ['Gas steam (old)', (53.06 + 25.3) * hr.gas_steam], ['Gas peaker', (53.06 + 25.3) * hr.OCGT], ['Gas combined cycle', (53.06 + 25.3) * hr.CCGT], ['Solar (utility)', 48], ['Nuclear', 12], ['Wind (onshore)', 11]];
  bars($('#c-lca'), lca.map(([l, v]) => ({ l, v, c: v > 200 ? 'var(--oi-verm)' : 'var(--oi-green)' })), null, f0, ' g');
  const H = D.history; line($('#c-hist'), [{ pts: H.map(h => [h.year, h.ci_lca]), c: 'var(--oi-green)', w: 3, dots: true }], { ylab: 'g CO₂e/kWh', xfmt: t => String(t) });
};

// ---------- 9 research validation ----------
let VAL = null;
R.validation = async () => {
  const el = $('#r-body'); if (!VAL) { try { VAL = await fetch('validation.json').then(r => r.json()); } catch (e) { VAL = { error: 1 }; } }
  const v = D.demand.validation.peak_mw, s = VAL.summary || {};
  const rows = (VAL.rows || []).map(r => `<tr${r.region === O.region ? ' style="font-weight:700"' : ''}><td>${esc(REG_NAME(r.region))}</td><td>${r.config.target_year}</td><td>${r.config.carbon_price ? '$190 lifecycle' : 'none'}</td><td class="n">${f2(r.rep_objective_busd)}</td><td class="n">${f2(r.full_objective_busd)}</td><td class="n">${r.objective_gap_pct > 0 ? '+' : ''}${f2(r.objective_gap_pct)}%</td><td class="n">${r.years_with_shortfall} of 7</td></tr>`).join('');
  el.innerHTML = `
  <h2 style="margin-top:28px">1. Demand model ${lab('obs')} ${lab('est')}</h2>
  <p>${esc(RNC())}: out-of-sample test on ${esc(D.demand.test_series.date[0])} to ${esc(D.demand.test_series.date.at(-1))} (never seen in training). Gradient boosting cut weather-only peak error from ${f1(v.A_conventional.test_mape_level_adjusted)}% (calendar model) to ${f1(v.C_gradient_boosting.test_mape_level_adjusted)}%; on the coldest days from ${f1(v.A_conventional.test_cold_mape_level_adjusted)}% to ${f1(v.C_gradient_boosting.test_cold_mape_level_adjusted)}%. Without the level adjustment the gradient-boosting model's bias over the test years is ${f1(v.C_gradient_boosting.test_bias_pct)}%: growth, not weather, is the harder part. ${regionValTable()} Details on the <a href="#demand">Future demand</a> page.</p>
  <h2 style="margin-top:28px">2. Representative days versus the full year</h2>
  <p>The fast optimizer solves ${O.rep_days['2025'].length} or so representative days (k-means clusters of observed days plus the highest-demand, highest net-demand, lowest-wind, hottest and coldest days). Each case was also solved on all 365 days, and the representative-day plan was then run through every day of all 7 weather years, in all 13 regions and the Lower 48 (weather year 2025, default settings for each region).</p>
  ${VAL.summary ? kpis([[`${f2(s.mean_abs_objective_gap_pct)}%`, 'average cost difference, representative days vs full year'], [`${f2(s.max_abs_objective_gap_pct)}%`, 'largest cost difference'], [`${s.configs_with_any_shortfall} of ${s.n}`, 'plans that run short in at least one other weather year', s.configs_with_any_shortfall > 0]]) : '<p class="note">Validation table could not load.</p>'}
  <p class="callout">The cost estimate from representative days is close to the full-year answer. Reliability is the weak point: plans without demand flexibility, or with a high carbon price and many renewables, often run short in other weather years (the cold snaps of 2019, 2021 and 2024 in the Central and Mid-Atlantic regions, heat in California). The site therefore offers a full-year, all-weather-years check for every plan.</p>
  <div class="scroll"><table><thead><tr><th>Region</th><th>Target year</th><th>Carbon price</th><th class="n">Cost, rep. days $B</th><th class="n">Cost, full year $B</th><th class="n">Difference</th><th class="n">Weather years with shortfall</th></tr></thead><tbody>${rows}</tbody></table></div>
  <p class="src"><b>Source:</b> pipeline/validate_optimizer.py (Python reference model), ${s.n} cases, ${s.runtime_s} s.</p>
  <h2 style="margin-top:28px">3. Browser solver versus Python solver</h2>
  <p>The optimizer exists twice: in JavaScript (runs here) and in Python (pipeline/opt_core.py), written separately from the same equations. The automated tests solve the same inputs with both and require identical answers. You can repeat the check now: it solves ${(VAL.reference || []).length} saved cases in your browser and compares them with the Python answers stored when the site was built.</p>
  <p><button class="btn alt" id="r-self">Run the self-check in this browser</button></p><div class="jobs" id="r-jobs"></div><div id="r-selfres"></div>
  <h2 style="margin-top:28px">4. What the models do not do yet</h2>
  <ul><li>One node per region: no transmission limits inside a region, and the Lower 48 is one copper plate with no limits between regions, so congestion and the cost of new lines are missing. Each region is planned alone; imports are capped at the 99th percentile of observed net imports and priced at an assumed $/MWh, and exports are not modelled.</li><li>Hydro follows each day's observed energy (it can be reshaped within the day); geothermal, biomass and other plants follow their observed output.</li><li>Solar and wind count toward the reserve at their output in the tightest hours, not a probabilistic capacity credit (ELCC); this flatters high-renewable plans.</li><li>Storage cannot move energy between representative days; long-duration storage is undervalued in fast mode.</li><li>Climate change shifts temperatures by month (delta method); changes in heat-wave length, humidity, wind and solar resource are not modelled.</li><li>Only 7 observed weather years: too few for a true loss-of-load-expectation study.</li><li>Costs are before tax credits, in 2024 dollars; no financing, taxes or market rules.</li><li>Demand growth is a single assumption; the demand model under-forecast recent growth.</li><li>No automatic data refresh yet: the pipeline is run by hand (see Data sources).</li></ul>`;
  $('#r-self').onclick = async () => {
    const out = []; clearJobs($('#r-jobs'));
    for (const c of VAL.reference || []) { try { const r = await job(c.label, c.params, $('#r-jobs')); out.push([c, r.objective_busd]); } catch (e) { out.push([c, NaN]); } }
    $('#r-selfres').innerHTML = `<table><thead><tr><th>Case</th><th class="n">Python $B</th><th class="n">This browser $B</th><th class="n">Difference</th></tr></thead><tbody>${out.map(([c, j]) => { const d = Math.abs(j / c.python_objective_busd - 1) * 100; return `<tr><td>${esc(c.label)}</td><td class="n">${c.python_objective_busd.toFixed(4)}</td><td class="n">${isFinite(j) ? j.toFixed(4) : 'failed'}</td><td class="n ${d < 0.01 ? 'status-ok' : 'status-no'}">${isFinite(d) ? d.toFixed(4) + '%' : '–'} ${d < 0.01 ? '✓ match' : '✕'}</td></tr>`; }).join('')}</tbody></table>`;
  };
};

// ---------- 10 data sources ----------
R.sources = () => {
  const q = O.display.quality || {};
  const src = [[`Hourly demand and generation by fuel, ${RNC()} (EIA-930, ${IS48() ? 'all' : 'its'} balancing authorities)`, 'obs', 'Catalyst Cooperative PUDL nightly build (AWS)', 'Through ' + D.demand.span[1], 'Daily', 'New all-time peak, or a month >3% off forecast → retrain demand model'],
    ['Power plant fleet, retirements, heat rates (EIA-860, EIA-923)', 'obs', 'PUDL out_eia__yearly_generators', '2025 release', 'Yearly (monthly early release)', 'Plants added or retired → re-solve'],
    [`Solar output profile, ${RNC()}: ${(q.solar || {}).kind || 'observed'}`, (q.solar || {}).label || 'obs', 'EIA-930 generation / EIA-860 capacity in operation that month', '2019-2025', 'Yearly', 'Region-years with implausible capacity factors are rescaled or borrowed (see Data catalog)'],
    [`Wind output profile, ${RNC()}: ${(q.wind || {}).kind || 'observed'}`, (q.wind || {}).label || 'obs', 'EIA-930 generation / EIA-860 capacity in operation that month', '2019-2025', 'Yearly', 'As above'],
    [IS48() ? 'Daily temperatures, 49 airports, load-weighted (NOAA GHCN-Daily)' : `Daily temperatures, ${O.display.stations.length} airports: ${O.display.stations.map(s => s[0]).join(', ')} (NOAA GHCN-Daily)`, 'obs', 'NOAA Open Data on AWS', 'Through ' + D.demand.span[1], 'Daily', 'Temperatures outside the training range → flag forecasts as extrapolated'],
    ['Climate projections (NASA NEX-GDDP-CMIP6)', 'fc', 'NASA on AWS; ' + O.cmip6_dT_month.models.join(', ') + '; SSP2-4.5, SSP5-8.5', 'v2.0', 'On NASA re-release', 'New version → recompute deltas'],
    ['7-day weather forecast (NWS)', 'fc', 'api.weather.gov, fetched by your browser', 'Live', 'Hourly', 'Display only'],
    ['Technology costs (NREL ATB 2024 v3)', 'fc', 'OEDI data lake (AWS); Market case, 30-year cost recovery', 'ATB 2024', 'Yearly', 'New ATB → update costs'],
    ['Demand model and climate sensitivity', 'est', 'This project (LightGBM + ridge regression)', D.built, 'On retrain', 'See Research validation'],
    ...(O.uri ? [['Winter Storm Uri unconstrained demand in Texas (10-20 Feb 2021)', 'est', 'This project: demand model estimate replacing curtailed observed ERCOT load', 'Fixed', 'n/a', `Estimated Texas peak ${f0(O.uri.estimated_peak_mw / 1000)} GW vs ${f0(O.uri.observed_peak_mw / 1000)} GW observed`]] : []),
    ['Imports from neighbouring regions', 'asm', `Cap ${f1(O.import_cap_mw / 1000)} GW = 99th percentile of observed net imports 2019-2025 (EIA-930 interchange); price and carbon of imports are assumptions you can change`, '2019-2025', 'Yearly', '–'],
    ['Lifecycle emission factors', 'obs', 'IPCC AR5 WGIII Annex III; EPA 40 CFR 98 Table C-1; Kallitsis et al. 2024 (batteries)', 'Published', 'Rare', 'New harmonized review → update'],
    ['Reserve margin, value of lost load, VPP limits, outage rates, degradation', 'asm', 'Chosen by you or set as documented defaults', '–', '–', 'Shown next to each control'],
    ['Global electricity', 'obs', 'Our World in Data (Ember, Energy Institute)', 'Latest year ' + Math.max(...D.world.map(c => c.year)), 'Yearly', 'Refresh map'],
    ['Synthetic data', 'syn', 'None used in any result', '–', '–', '–']];
  $('#s-src').innerHTML = '<thead><tr><th>Data</th><th>Type</th><th>Where from</th><th>Fresh through</th><th>Updates</th><th>What would trigger an update</th></tr></thead><tbody>' + src.map(r => `<tr><td>${esc(r[0])}</td><td>${lab(r[1])}</td>${r.slice(2).map(c => `<td>${esc(c)}</td>`).join('')}</tr>`).join('') + '</tbody>';
  const keys = [['EIA_API_KEY', 'U.S. Energy Information Administration', 'https://www.eia.gov/opendata/register.php', 'Free', 'Daily refresh of EIA-930 without waiting for PUDL'], ['NOAA_CDO_TOKEN', 'NOAA Climate Data Online', 'https://www.ncdc.noaa.gov/cdo-web/token', 'Free', 'More weather stations, humidity'], ['NREL_API_KEY', 'NREL Developer Network', 'https://developer.nrel.gov/signup/', 'Free', 'NSRDB solar and WIND Toolkit resource data, Cambium'], ['GRID_STATUS_API_KEY', 'Grid Status', 'https://www.gridstatus.io/api', 'Free tier; paid plans exist (not needed)', 'Real-time ISO load and prices'], ['CDS_API_KEY', 'Copernicus Climate Data Store (ERA5)', 'https://cds.climate.copernicus.eu/', 'Free', 'Gridded reanalysis weather, wind and solar']];
  $('#s-keys').innerHTML = '<thead><tr><th>Variable</th><th>Service</th><th>Register</th><th>Cost</th><th>What it would add</th></tr></thead><tbody>' + keys.map(k => `<tr><td><code>${k[0]}</code></td><td>${esc(k[1])}</td><td><a href="${k[2]}" rel="noopener">${esc(k[2].replace('https://', ''))}</a></td><td>${esc(k[3])}</td><td>${esc(k[4])}</td></tr>`).join('') + '</tbody>';
  $('#s-ver').innerHTML = [['0.4 · Nationwide (dev)', 'All 13 EIA-930 regions of the Lower 48 plus a Lower-48 total: a demand model, climate projections, fleet and optimizer inputs for each, a US region map, hydro and imports in the optimizer, per-region validation.'], ['0.3 · Phase 2 · 13 Dec 2026', 'Live optimizer in the browser (HiGHS WebAssembly), NREL ATB costs, 7 weather years incl. Uri, extreme-weather simulator, VPP economics, investment risk, model-based avoided emissions, reproducibility tests, colorblind-safe charts, 10-page layout.'], ['0.2 · 12 Dec 2026', 'Standalone public website and installable app; new logo; cinematic design.'], ['0.1 · 12 Dec 2026', 'First release: Texas case study, 3 demand models, 72 precomputed optimizer runs, world map.']].map(([h, p]) => `<div class="card" style="margin-bottom:12px"><h3>${esc(h)}</h3><p style="margin:0">${esc(p)}</p></div>`).join('');
};

// ---------- regions ----------
const REG_NAME = c => c === 'US48' ? 'Lower 48' : ((REG || []).find(r => r.region === c) || {}).name || c;
async function fetchRegion(code) {
  if (!RCACHE[code]) RCACHE[code] = fetch(`regions/${code}.json`).then(r => { if (!r.ok) throw new Error(code + ' ' + r.status); return r.json(); });
  return RCACHE[code];
}
async function setRegion(code, first) {
  document.body.classList.add('loading-region');
  try {
    const o = await fetchRegion(code);
    O = o; P.region = code;
    D.demand = o.display.demand; D.climate = o.display.climate; D.history = o.display.history; D.sample_hourly = o.display.sample_hourly;
    // fuel prices follow the region unless the user already set them for this region
    if (P._prices_for !== code) { P.gas_price = o.defaults.gas_usd_mmbtu; P.coal_price = o.defaults.coal_usd_mmbtu; P._prices_for = code; }
    if (LAST && (!LAST.params || LAST.params.region !== code)) LAST = null;
    saveP();
    $('#region').value = code;
    $$('.rn').forEach(e => { e.textContent = RN(); }); $$('.rnc').forEach(e => { e.textContent = RNC(); });
    $('#rg-desc').textContent = code === 'US48' ? 'All 13 regions on one copper plate (no transmission limits between them)' : o.region_desc;
    if ($('#p-gashint')) $('#p-gashint').textContent = `Default: ${RN()} 2025 delivered cost, $${f2(o.defaults.gas_usd_mmbtu)}/MMBtu (EIA-923).`;
    if ($('#p-imphint')) $('#p-imphint').textContent = `Import limit ${f1(o.import_cap_mw / 1000)} GW: 99th percentile of observed net imports 2019-2025 (EIA-930). Price is an assumption.`;
    dashDone = false; xInit = false;
    if (formInit) syncForm();
    const u = new URL(location.href); if (code === 'US48') u.searchParams.delete('region'); else u.searchParams.set('region', code); history.replaceState(null, '', u);
    route();
  } catch (e) { console.error('region', e); $('#o-title').textContent = 'Region data could not load: ' + (e.message || e); }
  finally { document.body.classList.remove('loading-region'); }
}
function drawUSMap() {
  const el = $('#us-map'); if (!el) return;
  const go = m => {
    const cur = O.region;
    el.innerHTML = `<svg viewBox="0 0 975 610" role="img" aria-label="Map of the United States by grid region. Click a region to open it.">${m.states.map(s => {
      const on = s.region && (cur === 'US48' || s.region === cur);
      return `<path d="${s.d}" data-r="${s.region || ''}" fill="${!s.region ? '#f4f6f7' : on ? 'var(--oi-orange)' : '#dfe7ec'}" stroke="${s.region ? '#fff' : '#8a99a6'}" stroke-width="1.2"${s.region ? '' : ' stroke-dasharray="3 3"'}${s.region ? ' style="cursor:pointer"' : ''}><title>${esc(s.name)}: ${s.region ? esc(REG_NAME(s.region)) : 'not covered (Alaska and Hawaii are not in EIA-930)'}</title></path>`;
    }).join('')}</svg>`;
    el.querySelectorAll('path[data-r]').forEach(p => { if (p.dataset.r) p.addEventListener('click', () => setRegion(p.dataset.r)); });
    const lst = $('#us-list');
    if (lst) {
      lst.innerHTML = REG.map(r => `<button class="chip" data-r="${r.region}" aria-pressed="${r.region === cur}">${esc(r.region === 'US48' ? 'Lower 48' : r.name)} <small>${f0(r.peak_gw)} GW</small></button>`).join('');
      lst.querySelectorAll('button').forEach(b => b.addEventListener('click', () => setRegion(b.dataset.r)));
    }
  };
  if (USMAP) go(USMAP); else fetch('regions/us_states.json').then(r => r.json()).then(m => { USMAP = m; go(m); }).catch(() => { el.innerHTML = '<p class="note">The map could not load; use the region menu at the top.</p>'; });
}
function drawStripes() {
  const el = $('#o-stripes'); if (!el || !O.display.tmax_daily || typeof d3 === 'undefined') return;
  const v = O.display.tmax_daily.c, ok = v.filter(x => x != null).sort((a, b) => a - b), lo = d3.quantile(ok, 0.02), hi = d3.quantile(ok, 0.98);
  const W = 1200, cv = document.createElement('canvas'); cv.width = W; cv.height = 64; const c = cv.getContext('2d');
  const col = d3.scaleSequential(t => d3.interpolateRdBu(1 - t)).domain([lo, hi]).clamp(true);
  v.forEach((x, i) => { c.fillStyle = x == null ? '#ccc' : col(x); c.fillRect(Math.floor(i * W / v.length), 0, Math.ceil(W / v.length) + 1, 64); });
  el.style.background = `url(${cv.toDataURL()}) center/100% 100% no-repeat`;
  el.setAttribute('aria-label', `Daily maximum temperature stripes, ${RN()}, 2016 to 2025`);
  $('#o-stripes-h').textContent = `Ten years of ${RN()} weather, one stripe per day`;
  $('#o-stripes-n').textContent = `Blue for cold, red for heat: daily maximum temperature 2016 to 2025, about ${f0(lo)} °C to ${f0(hi)} °C (NOAA GHCN-Daily, ${IS48() ? 'load-weighted mean of 49 airports' : 'mean of ' + O.display.stations.map(s => s[0]).join(', ')}).`;
}
function regionValTable() {
  if (!REG) return '';
  return `</p><p class="note">Every region's demand model on the same test (2024-2025, never seen in training), weather-only peak error after level adjustment:</p><div class="scroll"><table><thead><tr><th>Region</th><th class="n">Peak GW</th><th class="n">Calendar-only model</th><th class="n">Gradient boosting</th></tr></thead><tbody>${REG.map(r => `<tr${r.region === O.region ? ' style="font-weight:700"' : ''}><td>${esc(REG_NAME(r.region))}</td><td class="n">${f0(r.peak_gw)}</td><td class="n">${r.dm_a != null ? f1(r.dm_a) + '%' : '–'}</td><td class="n">${r.dm != null ? f1(r.dm) + '%' : '–'}</td></tr>`).join('')}</tbody></table></div><p>`;
}

// ---------- boot ----------
syncSeg();
Promise.all([fetch('data.json').then(r => r.json()), fetch('regions/index.json').then(r => r.json())]).then(async ([d, idx]) => {
  D = d; REG = idx.regions; $('#f-built').textContent = d.built;
  if (!REG.some(r => r.region === P.region)) P.region = 'US48';
  $('#region').innerHTML = REG.map(r => `<option value="${r.region}">${esc(r.region === 'US48' ? 'Lower 48 (all regions)' : r.name)}</option>`).join('');
  $('#region').addEventListener('change', e => setRegion(e.target.value));
  await setRegion(P.region, true);
}).catch(e => { console.error('boot', e); $('#o-title').textContent = 'Data could not load. Please refresh.'; });
if ('serviceWorker' in navigator && location.protocol === 'https:') navigator.serviceWorker.register('sw.js').catch(() => { });
let deferredInstall = null; addEventListener('beforeinstallprompt', e => { e.preventDefault(); deferredInstall = e; const b = $('#install'); b.hidden = false; b.onclick = async () => { deferredInstall.prompt(); await deferredInstall.userChoice; b.hidden = true; }; });
}
