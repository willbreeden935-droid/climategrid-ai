"""Store Python reference answers for the in-browser self-check (Research validation page) and the Node/pytest comparison.
Five Texas cases (kept from v0.3) plus the default 2035 plan in every other region and the Lower 48."""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
from opt_core import REGIONS, load_data, regional_defaults, solve  # noqa: E402

CASES = [('Texas: 2035 plan, moderate warming, 2025 weather', 'TEX', dict(target_year=2035)),
         ('Texas: 2050 plan, $190/t lifecycle carbon', 'TEX', dict(target_year=2050, carbon_price=190, carbon_basis='lifecycle')),
         ('Texas: 2040 plan, 2021 weather (Uri), 10 GW data centers, 30% flexible', 'TEX', dict(target_year=2040, weather_year=2021, large_load_gw=10, dc_flex_share=0.3)),
         ('Texas: 2045 plan, high emissions, Advanced costs, no nuclear', 'TEX', dict(target_year=2045, climate='ssp585', cost_scenario='Advanced', allow=dict(nuclear=False))),
         ("Texas: today's fleet through Uri with 30% thermal outages", 'TEX', dict(target_year=2026, weather_year=2021, mode='dispatch', days=[36, 52], thermal_outage=0.3, fixed_build={}, use_reserve=False))]
CASES += [(f'{r}: 2035 plan, default settings', r, dict(target_year=2035)) for r in REGIONS if r != 'TEX']
ref = []
for label, region, p0 in CASES:
    data = load_data(region)
    p = dict(regional_defaults(data), region=region, **p0)
    r = solve(data, p)
    ref.append(dict(label=label, params=p, python_objective_busd=r['objective_busd'], python_unserved_gwh=r['unserved_gwh'], python_build={k: round(v, 3) for k, v in r['build'].items()}))
    print(label, round(r['objective_busd'], 4), round(r['unserved_gwh'], 2))
f = os.path.join(os.path.dirname(__file__), '..', 'site', 'validation.json')
v = json.load(open(f))
v['reference'] = ref
json.dump(v, open(f, 'w'), indent=0)
