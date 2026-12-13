"""Browser model (site/opt-core.js, run in Node with the same HiGHS WebAssembly the site uses) vs Python reference model."""
import json, os, shutil, subprocess
import pytest
from opt_core import load_data, solve
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REF = json.load(open(os.path.join(ROOT, 'site', 'validation.json')))['reference']
DATA = {}


def data_for(case):
    reg = case['params'].get('region', 'TEX')
    if reg not in DATA:
        DATA[reg] = load_data(reg)
    return DATA[reg]


@pytest.mark.parametrize('case', REF, ids=[c['label'] for c in REF])
def test_python_matches_stored_reference(case):
    r = solve(data_for(case), case['params'])
    assert r['objective_busd'] == pytest.approx(case['python_objective_busd'], rel=1e-6)


@pytest.mark.skipif(shutil.which('node') is None, reason='node not installed')
@pytest.mark.parametrize('case', REF, ids=[c['label'] for c in REF])
def test_browser_matches_python(case):
    out = subprocess.run(['node', os.path.join(ROOT, 'tests', 'run_js.mjs'), json.dumps(case['params'])], capture_output=True, text=True, check=True)
    js = json.loads(out.stdout)
    assert js['status'] == 'optimal'
    assert js['objective_busd'] == pytest.approx(case['python_objective_busd'], rel=1e-5)
    assert js['unserved_gwh'] == pytest.approx(case['python_unserved_gwh'], abs=0.5)
    for k, v in case['python_build'].items():
        assert js['build'][k] == pytest.approx(v, rel=1e-3, abs=1.0)
