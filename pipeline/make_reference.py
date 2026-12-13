"""Store Python reference answers for the in-browser self-check (Research validation page) and the Node/pytest comparison."""
import json, os, sys
sys.path.insert(0, os.path.dirname(__file__))
from opt_core import load_data, solve
CASES = [('2035 plan, moderate warming, 2025 weather', dict(target_year=2035)),
         ('2050 plan, $190/t lifecycle carbon', dict(target_year=2050, carbon_price=190, carbon_basis='lifecycle')),
         ('2040 plan, 2021 weather (Uri), 10 GW data centers, 30% flexible', dict(target_year=2040, weather_year=2021, large_load_gw=10, dc_flex_share=0.3)),
         ('2045 plan, high emissions, Advanced costs, no nuclear', dict(target_year=2045, climate='ssp585', cost_scenario='Advanced', allow=dict(nuclear=False))),
         ('Today\'s fleet through Uri with 30% thermal outages', dict(target_year=2026, weather_year=2021, mode='dispatch', days=[36, 52], thermal_outage=0.3, fixed_build={}, use_reserve=False))]
data = load_data()
ref = []
for label, p in CASES:
    r = solve(data, p)
    ref.append(dict(label=label, params=p, python_objective_busd=r['objective_busd'], python_unserved_gwh=r['unserved_gwh'], python_build={k: round(v, 3) for k, v in r['build'].items()}))
    print(label, round(r['objective_busd'], 4), round(r['unserved_gwh'], 2))
f = os.path.join(os.path.dirname(__file__), '..', 'site', 'validation.json')
v = json.load(open(f)); v['reference'] = ref
json.dump(v, open(f, 'w'), indent=0)
