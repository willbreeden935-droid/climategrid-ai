"""Validation of the representative-day optimizer against full chronological runs (Python reference model), every region.

For each region and configuration:
  1. plan on representative days (what the website runs by default)
  2. plan on all 365 days chronologically
  3. dispatch the representative-day plan through the full chronological year of every observed weather year 2019-2025
Writes the summary and rows of site/validation.json (the Research validation page); make_reference.py adds the reference cases."""
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(__file__))
from opt_core import REGIONS, load_data, regional_defaults, solve  # noqa: E402

CONFIGS = [dict(target_year=2035), dict(target_year=2050, carbon_price=190, carbon_basis='lifecycle')]
KEYS = ['solar', 'wind', 'CCGT', 'OCGT', 'nuclear', 'batP', 'batE', 'DR']
rows = []
t0 = time.time()
for region in sys.argv[1:] or REGIONS:
    data = load_data(region)
    for c0 in CONFIGS:
        c = dict(regional_defaults(data), **c0)
        rep = solve(data, dict(c, mode='plan'))
        full = solve(data, dict(c, mode='full'))
        cap_rep = sum(rep['build'][k] for k in KEYS if k != 'batE')
        cap_full = sum(full['build'][k] for k in KEYS if k != 'batE')
        stress = {}
        for wy in data['years']:
            d = solve(data, dict(c, mode='dispatch', weather_year=wy, days=[0, 364], fixed_build=rep['build']))
            stress[str(wy)] = round(d['unserved_gwh'], 2)
        row = dict(region=region, config=dict(c0, weather_year=2025), rep_objective_busd=round(rep['objective_busd'], 3), full_objective_busd=round(full['objective_busd'], 3),
                   objective_gap_pct=round((rep['objective_busd'] / full['objective_busd'] - 1) * 100, 2),
                   rep_build_gw={k: round(rep['build'][k] / 1000, 2) for k in KEYS}, full_build_gw={k: round(full['build'][k] / 1000, 2) for k in KEYS},
                   new_capacity_gap_pct=round((cap_rep / cap_full - 1) * 100, 2) if cap_full > 1 else None,
                   full_year_unserved_gwh_by_weather_year=stress, years_with_shortfall=sum(1 for v in stress.values() if v > 0.5))
        rows.append(row)
        print(f"{region:5} {c0['target_year']} cp{c.get('carbon_price', 0):>3}  rep {row['rep_objective_busd']:8.2f}  full {row['full_objective_busd']:8.2f}  gap {row['objective_gap_pct']:+5.2f}%  "
              f"shortfall years {row['years_with_shortfall']}/7  {stress}", flush=True)
summary = dict(n=len(rows), regions=len({r['region'] for r in rows}), runtime_s=round(time.time() - t0),
               max_abs_objective_gap_pct=max(abs(r['objective_gap_pct']) for r in rows),
               mean_abs_objective_gap_pct=round(sum(abs(r['objective_gap_pct']) for r in rows) / len(rows), 2),
               configs_with_any_shortfall=sum(1 for r in rows if r['years_with_shortfall'] > 0))
f = os.path.join(os.path.dirname(__file__), '..', 'site', 'validation.json')
old = json.load(open(f)) if os.path.exists(f) else {}
json.dump(dict(summary=summary, rows=rows, reference=old.get('reference', [])), open(f, 'w'), indent=0)
print(json.dumps(summary))
