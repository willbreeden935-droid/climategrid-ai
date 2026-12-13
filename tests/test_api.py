import time
import pytest
fastapi = pytest.importorskip('fastapi')
from fastapi.testclient import TestClient  # noqa: E402
from api.main import app  # noqa: E402
c = TestClient(app)


def test_health_and_scenarios():
    assert c.get('/api/v1/health').json()['status'] == 'ok'
    assert len(c.get('/api/v1/climate/scenarios').json()['scenarios']['ssp245']) == 12


def test_demand_project():
    r = c.get('/api/v1/demand/project', params=dict(target_year=2050, climate='ssp245')).json()
    assert r['climate_effect_energy_pct'] > 0 and r['peak_gw'] > 80


def test_job_roundtrip():
    j = c.post('/api/v1/optimization/run', json={'target_year': 2035}).json()
    for _ in range(100):
        s = c.get(f"/api/v1/jobs/status/{j['job_id']}").json()
        if s['status'] in ('done', 'failed'): break
        time.sleep(0.1)
    assert s['status'] == 'done' and s['result']['status'] == 'optimal'


def test_validation_rejects_bad_input():
    assert c.post('/api/v1/optimization/run', json={'climate': 'ssp999'}).status_code == 422
