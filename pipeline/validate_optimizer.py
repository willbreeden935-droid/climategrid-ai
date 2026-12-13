"""Validation of the representative-day optimizer against full chronological runs (Python reference model).

For each configuration:
  1. plan on representative days (what the website runs by default, about 0.1 s)
  2. plan on all 365 days chronologically (about 3 s)
  3. dispatch the representative-day plan through the full chronological year of every observed weather year 2019-2025
Writes site/validation.json (shown on the Research Validation page) and prints a summary table."""
import json, os, sys, itertools, time
sys.path.insert(0, os.path.dirname(__file__))
from opt_core import load_data, solve

data = load_data()
YEARS = data['years']
configs = []
for ty, wy, (cp, basis), flex in itertools.product([2035, 2050], [2021, 2023, 2025], [(0, 'direct'), (190, 'lifecycle')], [True, False]):
    configs.append(dict(target_year=ty, weather_year=wy, carbon_price=cp, carbon_basis=basis,
                        allow=dict(vpp=flex, ee=flex)))
rows = []
t0 = time.time()
for c in configs:
    rep = solve(data, dict(c, mode='plan'))
    full = solve(data, dict(c, mode='full'))
    keys = ['solar', 'wind', 'CCGT', 'OCGT', 'nuclear', 'batP', 'batE', 'DR']
    cap_rep = sum(rep['build'][k] for k in keys if k != 'batE'); cap_full = sum(full['build'][k] for k in keys if k != 'batE')
    stress = {}
    for wy in YEARS:
        d = solve(data, dict(c, mode='dispatch', weather_year=wy, days=[0, 364], fixed_build=rep['build']))
        stress[str(wy)] = round(d['unserved_gwh'], 2)
    row = dict(config=c, rep_objective_busd=round(rep['objective_busd'], 3), full_objective_busd=round(full['objective_busd'], 3),
               objective_gap_pct=round((rep['objective_busd'] / full['objective_busd'] - 1) * 100, 2),
               rep_build_gw={k: round(rep['build'][k] / 1000, 2) for k in keys}, full_build_gw={k: round(full['build'][k] / 1000, 2) for k in keys},
               new_capacity_gap_pct=round((cap_rep / cap_full - 1) * 100, 2) if cap_full > 1 else None,
               full_year_unserved_gwh_by_weather_year=stress,
               years_with_shortfall=sum(1 for v in stress.values() if v > 0.5))
    rows.append(row)
    print(f"{c['target_year']} wy{c['weather_year']} cp{c['carbon_price']:>3} flex={int(c['allow']['vpp'])}  rep {row['rep_objective_busd']:7.2f}  full {row['full_objective_busd']:7.2f}  gap {row['objective_gap_pct']:+5.2f}%  "
          f"cap gap {row['new_capacity_gap_pct']}%  shortfall years {row['years_with_shortfall']}/7  {stress}", flush=True)
summary = dict(n=len(rows), runtime_s=round(time.time() - t0),
               max_abs_objective_gap_pct=max(abs(r['objective_gap_pct']) for r in rows),
               mean_abs_objective_gap_pct=round(sum(abs(r['objective_gap_pct']) for r in rows) / len(rows), 2),
               configs_with_any_shortfall=sum(1 for r in rows if r['years_with_shortfall'] > 0))
json.dump(dict(summary=summary, rows=rows), open(os.path.join(os.path.dirname(__file__), '..', 'site', 'validation.json'), 'w'), indent=0)
print(json.dumps(summary))
