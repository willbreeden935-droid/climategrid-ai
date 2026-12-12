"""Step 6: scenario grid x 4 planning strategies + reliability stress test + Pareto frontiers -> out/scenarios.json"""
import sys, os, json, itertools, numpy as np, pandas as pd
sys.path.insert(0,os.path.dirname(__file__))
from capacity_lp import solve
from params import tech
D=os.path.expanduser("~/data"); OUT=os.path.expanduser("~/cg/out")
CL=json.load(open(f"{OUT}/climate.json"))
SCC=190.0   # US EPA (2023) social cost of CO2, 2020 emissions, 2% near-term discount, 2020$
LEAD={'solar':2,'wind':3,'CCGT':5,'OCGT':3,'nuclear':12,'bat_P':2,'DR':1}   # typical years from decision to operation (assumption table in METHODOLOGY.md)
h=pd.read_parquet(f'{D}/ercot_hourly.parquet').mw
SCALE23=h[h.index.year==2025].sum()/h[h.index.year==2023].sum()
def ratio(clim,Y):
  if clim=='none': return None,0.0
  r=pd.read_csv(f"{D}/climate_ratio_{clim}_{Y}.csv",index_col=0,parse_dates=True).r
  return r, CL['scen'][f'{clim}_{Y}']['dT_jja']['mean']
def summarize(r):
  r=dict(r); r.pop('hourly',None)
  nm=r['new_mw']; tot=sum(v for k,v in nm.items() if k in LEAD)
  r['lead_years']=sum(nm[k]*LEAD[k] for k in LEAD)/tot if tot>1 else 0
  return r
def stress(build,Y,clim,growth,dT,strategy):
  # same build, 2023 (record-heat year) weather and load shape scaled to 2025 level, climate shift applied via dT derates only
  fb={k:build[k] for k in ['solar','wind','CCGT','OCGT','nuclear','bat_P','bat_E','DR']}
  clim_f=1+(CL['scen'][f'{clim}_{Y}']['peak_pct_mean']['mean']/100 if clim!='none' else 0)
  r=solve(target_year=Y,weather_year=2023,base_year_load_scale=SCALE23*clim_f,demand_growth=growth,climate_daily_ratio=None,
          dT_summer=dT,strategy=strategy,fixed_build=fb,ee_max=build.get('ee_frac',0)+1e-9,reserve=False)
  return r.get('unserved_gwh')
res=[]
for Y,clim,gr in itertools.product([2035,2050],['none','ssp245','ssp585'],[0.01,0.02,0.03]):
  cy=2030 if Y==2035 else 2050
  rat,dT=ratio(clim,Y)
  for s in [1,2,3,4]:
    if s==1:   # conventional: plan on non-climate demand, then face the climate-adjusted world
      plan=solve(target_year=Y,demand_growth=gr,strategy=2,cost_year=cy)
      fb={k:plan['new_mw'][k] for k in plan['new_mw']}
      r=solve(target_year=Y,demand_growth=gr,climate_daily_ratio=rat,dT_summer=dT,strategy=2,cost_year=cy,fixed_build=fb)
      r['planned_for']='historical-climate demand'
    else:
      r=solve(target_year=Y,demand_growth=gr,climate_daily_ratio=rat,dT_summer=dT,strategy=s,cost_year=cy,
              carbon_price=SCC if s==4 else 0,lifecycle=(s==4))
    r=summarize(r)
    r['stress_unserved_gwh']=stress({**r['new_mw'],'ee_frac':r['ee_frac']},Y,clim,gr,dT,2 if s<3 else 3)
    r.update(year=Y,climate=clim,growth=gr,strategy=s)
    res.append(r); print(Y,clim,gr,s,round(r['annual_system_cost_busd'],2),round(r['lifecycle_emissions_mt'],1),round(r['unserved_gwh'],1),r['stress_unserved_gwh'],flush=True)
# Pareto (cost vs lifecycle emissions) for 2035 & 2050, ssp245, 2%/yr, with and without demand flexibility
par=[]
for Y in [2035,2050]:
  cy=2030 if Y==2035 else 2050; rat,dT=ratio('ssp245',Y)
  for s in [2,3]:
    base=solve(target_year=Y,demand_growth=0.02,climate_daily_ratio=rat,dT_summer=dT,strategy=s,cost_year=cy)
    e0=base['lifecycle_emissions_mt']
    for f in [1.0,0.85,0.7,0.55,0.45,0.35,0.28,0.22]:
      r=solve(target_year=Y,demand_growth=0.02,climate_daily_ratio=rat,dT_summer=dT,strategy=s,cost_year=cy,lca_cap=e0*f*1e6)
      if r.get('status')!='ok': continue
      r=summarize(r); r.update(year=Y,strategy=s,cap_frac=f); par.append(r); print('pareto',Y,s,f,round(r['annual_system_cost_busd'],2),round(r['lifecycle_emissions_mt'],1),flush=True)
T=tech(2030)
json.dump({'grid':res,'pareto':par,'scc':SCC,'lead_years':LEAD,'tech2030':T,'tech2050':tech(2050)},open(f"{OUT}/scenarios.json",'w'))
