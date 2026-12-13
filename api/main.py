"""ClimateGrid AI API (FastAPI). Optional server version of the in-browser optimizer: same model (pipeline/opt_core.py), same inputs (site/opt.json).

Not deployed yet: the public website runs everything in the browser and needs no server. Deploying this would need a host
(see docs/DEPLOYMENT.md). Run locally:  uvicorn api.main:app --reload   then open http://127.0.0.1:8000/docs
"""
import os, sys, threading, time, uuid
from concurrent.futures import ThreadPoolExecutor
from typing import Optional
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'pipeline'))
from opt_core import DEFAULTS, load_data, solve  # noqa: E402

DATA = load_data()
app = FastAPI(title='ClimateGrid AI API', version='0.3.0',
              description='Climate-adjusted demand, capacity-expansion optimization and reliability analysis for ERCOT. All data public; no keys needed.')
POOL = ThreadPoolExecutor(max_workers=int(os.getenv('CG_WORKERS', '2')))
JOBS: dict = {}
LOCK = threading.Lock()
MAX_JOBS = 500


class OptParams(BaseModel):
    target_year: int = Field(2035, ge=2026, le=2060)
    weather_year: int = Field(2025, ge=2019, le=2025)
    climate: str = Field('ssp245', pattern='^(none|ssp245|ssp585)$')
    extra_dT: float = Field(0, ge=0, le=6)
    growth: float = Field(0.02, ge=-0.02, le=0.08)
    large_load_gw: float = Field(0, ge=0, le=100)
    dc_flex_share: float = Field(0, ge=0, le=1)
    cost_scenario: str = Field('Moderate', pattern='^(Conservative|Moderate|Advanced)$')
    gas_price: float = Field(3.15, gt=0, le=30)
    carbon_price: float = Field(0, ge=0, le=1000)
    carbon_basis: str = Field('direct', pattern='^(direct|lifecycle)$')
    discount: float = Field(0.07, ge=0, le=0.2)
    reserve_margin: float = Field(0.15, ge=0, le=0.5)
    voll: float = Field(10000, ge=500, le=50000)
    mode: str = Field('plan', pattern='^(plan|full|dispatch)$')
    days: Optional[list[int]] = None
    fixed_build: Optional[dict[str, float]] = None
    allow: Optional[dict[str, bool]] = None
    thermal_outage: float = Field(0, ge=0, le=0.9)
    wind_mult: float = Field(1, ge=0, le=2)
    solar_mult: float = Field(1, ge=0, le=2)
    vpp_max_share: float = Field(0.10, ge=0, le=0.5)
    vpp_hours: float = Field(4, ge=0, le=24)
    vpp_rebound: float = Field(0.10, ge=0, le=1)
    vpp_availability: float = Field(0.85, ge=0, le=1)
    vpp_cost_kw_yr: float = Field(45, ge=0, le=500)

    def clean(self):
        return {k: v for k, v in self.model_dump().items() if v is not None}


def _run(job_id, params):
    with LOCK: JOBS[job_id].update(status='running', started=time.time())
    try:
        r = solve(DATA, params)
        with LOCK: JOBS[job_id].update(status='done' if r.get('status') == 'optimal' else 'failed', result=r, finished=time.time())
    except Exception as e:  # report solver errors to the caller rather than crashing the worker
        with LOCK: JOBS[job_id].update(status='failed', error=str(e), finished=time.time())


@app.get('/api/v1/health')
def health():
    return {'status': 'ok', 'model': 'opt_core', 'inputs_version': DATA['version']}


@app.get('/api/v1/climate/scenarios')
def climate_scenarios():
    """CMIP6 ensemble-mean monthly warming (deg C, 2045-2054 vs 2005-2014) for the ERCOT weather-station cells."""
    m = DATA['cmip6_dT_month']
    return {'scenarios': {'ssp245': m['ssp245'], 'ssp585': m['ssp585']}, 'models': m['models'], 'scaling': m['note'], 'label': 'projection'}


@app.get('/api/v1/demand/project')
def demand_project(target_year: int = 2035, climate: str = 'ssp245', growth: float = 0.02, weather_year: int = 2025, extra_dT: float = 0.0):
    """Peak and annual energy for one target year: observed weather-year shape x growth x climate effect (estimated)."""
    from opt_core import inputs, params
    if climate not in ('none', 'ssp245', 'ssp585') or str(weather_year) not in DATA['series']:
        raise HTTPException(422, 'unknown climate or weather year')
    p = params(dict(target_year=target_year, climate=climate, growth=growth, weather_year=weather_year, extra_dT=extra_dT, mode='full'))
    p0 = params(dict(p, climate='none', extra_dT=0))
    I, I0 = inputs(DATA, p), inputs(DATA, p0)
    return {'target_year': target_year, 'peak_gw': float(I['L'].max() / 1000), 'energy_twh': float(I['L'].sum() * 3 / 1e6),
            'climate_effect_peak_pct': float((I['L'].max() / I0['L'].max() - 1) * 100), 'climate_effect_energy_pct': float((I['L'].sum() / I0['L'].sum() - 1) * 100),
            'label': 'estimate'}


@app.post('/api/v1/optimization/run')
def optimization_run(p: OptParams):
    """Queue an optimization; poll /api/v1/jobs/status/{job_id}."""
    with LOCK:
        if sum(1 for j in JOBS.values() if j['status'] in ('queued', 'running')) >= 20:
            raise HTTPException(429, 'too many jobs in the queue')
        if len(JOBS) > MAX_JOBS:
            for k in sorted(JOBS, key=lambda k: JOBS[k]['created'])[:100]: JOBS.pop(k)
        job_id = uuid.uuid4().hex
        JOBS[job_id] = {'job_id': job_id, 'status': 'queued', 'created': time.time(), 'params': p.clean()}
    POOL.submit(_run, job_id, p.clean())
    return {'job_id': job_id, 'status': 'queued'}


@app.post('/api/v1/reliability/analyze')
def reliability_analyze(p: OptParams):
    """Run a fixed build through every observed weather year (full chronological dispatch). Synchronous; about 3 s."""
    if not p.fixed_build:
        raise HTTPException(422, 'fixed_build is required (MW by technology, as returned in result.build)')
    out = {}
    for wy in DATA['years']:
        r = solve(DATA, dict(p.clean(), mode='dispatch', weather_year=wy, days=[0, 364]))
        out[str(wy)] = {'unserved_gwh': r.get('unserved_gwh'), 'peak_gw': r.get('peak_gw')}
    vals = [v['unserved_gwh'] for v in out.values()]
    return {'by_weather_year': out, 'eue_gwh_per_year': sum(vals) / len(vals), 'years_with_shortfall': sum(v > 0.5 for v in vals), 'label': 'estimate'}


@app.get('/api/v1/jobs/status/{job_id}')
def job_status(job_id: str):
    j = JOBS.get(job_id)
    if not j: raise HTTPException(404, 'unknown job')
    return j


@app.get('/api/v1/defaults')
def defaults():
    return DEFAULTS
