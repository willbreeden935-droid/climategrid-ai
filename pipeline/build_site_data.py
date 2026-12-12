"""Collect pipeline outputs into site/data.json (what the website reads)."""
import json, os, pandas as pd, numpy as np, datetime as dt, sys
sys.path.insert(0,os.path.dirname(__file__))
from params import tech, LCA_G_PER_KWH, FX, DISCOUNT
D=os.path.expanduser("~/data"); OUT=os.path.expanduser("~/cg/out"); SITE=os.path.expanduser("~/cg/site"); os.makedirs(SITE,exist_ok=True)
dm=json.load(open(f"{OUT}/demand_model.json"));
cl=json.load(open(f"{OUT}/climate.json")); sc=json.load(open(f"{OUT}/scenarios.json"))
gl=json.load(open(f"{OUT}/global.json")); gw=json.load(open(f"{OUT}/global_warming.json")) if os.path.exists(f"{OUT}/global_warming.json") else {}
# ERCOT history: annual demand, peak, generation mix, carbon intensity (direct and lifecycle)
h=pd.read_parquet(f'{D}/ercot_hourly.parquet').mw; p=pd.read_parquet(f'{D}/ercot_gen_by_source.parquet')
yrs=range(2019,2026)
gas_dir=0.198/0.50; # fleet-average gas heat-rate assumption (50% LHV efficiency) for direct factor
F_DIR={'coal':0.944,'gas':gas_dir,'oil':0.75}
F_LCA={'coal':0.820,'gas':0.490,'nuclear':0.012,'solar':0.048,'wind':0.011,'hydro':0.024,'oil':0.75}
hist=[]
for y in yrs:
  py=p[p.index.year==y]; mix={k:float(py[k].clip(lower=0).sum()/1e6) for k in ['coal','gas','nuclear','solar','wind'] if k in py}
  mix['other']=float(py.drop(columns=[c for c in py.columns if c.startswith(('solar','wind'))]+['coal','gas','nuclear'],errors='ignore').clip(lower=0).sum().sum()/1e6)
  tot=sum(mix.values())
  hist.append(dict(year=y,demand_twh=float(h[h.index.year==y].sum()/1e6),peak_gw=float(h[h.index.year==y].max()/1000),mix=mix,
     ci_direct=sum(mix.get(k,0)*F_DIR.get(k,0) for k in mix)/tot*1000, ci_lca=sum(mix.get(k,0)*F_LCA.get(k,0) for k in mix)/tot*1000))
for i,r in enumerate(sc['grid']): r['strategy']=i%4+1   # strategy 1 is solved with strategy=2 settings on a fixed build
T=tech(2030)
techs=[]
for k,lab in [('solar','Utility solar'),('wind','Onshore wind'),('CCGT','Gas combined cycle'),('OCGT','Gas peaker'),('nuclear','Nuclear')]:
  t=T[k]; techs.append(dict(key=k,label=lab,capex_per_kw=t['capex']/1000,life=t['life'],fixed_per_kw_yr=t['fixed']/1000,
    var_per_mwh=t['vom'],direct_g=t.get('direct',0)*1000,lca_g={'solar':48,'wind':11,'CCGT':490,'OCGT':round((t['direct']+t['upstream'])*1000),'nuclear':12}[k],
    embodied_t_per_mw=t.get('embodied_t_per_mw',0)))
techs.append(dict(key='battery',label='Battery (4-hour)',capex_per_kw=(T['bat_P']['capex']+4*T['bat_E']['capex'])/1000,life=T['bat_E']['life'],
  fixed_per_kw_yr=(T['bat_P']['fixed']+4*T['bat_E']['fixed'])/1000,var_per_mwh=0.5,direct_g=0,lca_g=None,embodied_t_per_mw=4*90))
data=dict(built=dt.date.today().isoformat(),fx=FX,discount=DISCOUNT,demand=dm,climate=cl,scen=sc['grid'],pareto=sc['pareto'],scc=sc['scc'],lead=sc['lead_years'],
  dr_fixed_kw_yr=T['DR_fixed']/1000,ee_cost=T['EE_cost_per_mwh'],ocgt=dict(capex_kw=T['OCGT']['capex']/1000,fixed_kw_yr=T['OCGT']['fixed']/1000),
  ccgt=dict(capex_kw=T['CCGT']['capex']/1000,fixed_kw_yr=T['CCGT']['fixed']/1000),
  history=hist,techs=techs,world=gl,warming=gw,existing=sc['grid'][0]['existing_mw'])
def clean(o):
  if isinstance(o,float): return None if (np.isnan(o) or np.isinf(o)) else round(o,4)
  if isinstance(o,dict): return {k:clean(v) for k,v in o.items()}
  if isinstance(o,list): return [clean(v) for v in o]
  return o
json.dump(clean(data),open(f"{SITE}/data.json",'w'),separators=(',',':'))
print(os.path.getsize(f"{SITE}/data.json"))
print([ (x['year'],round(x['ci_direct']),round(x['ci_lca'])) for x in hist])
data['shapes']=json.load(open(f"{OUT}/world_shapes.json"))
y25=h[h.index.year==2025].interpolate().bfill()
data['sample_hourly']={'start':str(y25.index[0])[:16],'mw':[int(v) for v in y25.values]}
json.dump(clean(data),open(f"{SITE}/data.json",'w'),separators=(',',':'))
print('with sample',os.path.getsize(f"{SITE}/data.json"))
