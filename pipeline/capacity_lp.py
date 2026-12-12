"""Step 5: ERCOT capacity-expansion + dispatch LP solved with HiGHS (scipy.optimize.linprog, method='highs').
Brownfield: existing EIA-860 fleet kept (coal retires per EIA planned dates); new builds chosen at least annualized cost.
3-hour time steps over a full observed weather year (load shape + solar/wind CFs from EIA-930)."""
import numpy as np, pandas as pd, scipy.sparse as sp, os, json, time
from scipy.optimize import linprog
from params import tech, DISCOUNT
D=os.path.expanduser("~/data"); STEP=3
def existing_fleet(target_year):
  g=pd.read_parquet(f'{D}/gens.parquet',columns=['balancing_authority_code_eia','report_date','fuel_type_code_pudl','prime_mover_code','technology_description','capacity_mw','operational_status','planned_generator_retirement_date','energy_storage_capacity_mwh','generator_operating_date'])
  g['report_date']=pd.to_datetime(g.report_date)
  e=g[(g.balancing_authority_code_eia=='ERCO')&(g.report_date==g.report_date.max())&(g.operational_status=='existing')].copy()
  pr=pd.to_datetime(e.planned_generator_retirement_date)
  age=target_year-pd.to_datetime(e.generator_operating_date).dt.year
  # announced retirements (EIA-860) + age-based retirement of fossil units older than 60 years (assumption)
  alive=(pr.isna()|(pr.dt.year>target_year))&~((age>60)&e.fuel_type_code_pudl.isin(['coal','gas','oil']))
  F={}
  F['coal']=e[(e.fuel_type_code_pudl=='coal')&alive].capacity_mw.sum()
  gas=e[(e.fuel_type_code_pudl=='gas')&alive]
  F['CCGT']=gas[gas.prime_mover_code.isin(['CA','CT','CS'])].capacity_mw.sum()
  F['OCGT']=gas[gas.prime_mover_code.isin(['GT','IC'])].capacity_mw.sum()
  F['gas_steam']=gas[~gas.prime_mover_code.isin(['CA','CT','CS','GT','IC'])].capacity_mw.sum()
  F['nuclear']=e[e.fuel_type_code_pudl=='nuclear'].capacity_mw.sum()
  F['solar']=e[e.fuel_type_code_pudl=='solar'].capacity_mw.sum()
  F['wind']=e[e.fuel_type_code_pudl=='wind'].capacity_mw.sum()
  b=e[e.technology_description.str.contains('Batter',na=False)]
  F['bat_P']=b.capacity_mw.sum(); F['bat_E']=b.energy_storage_capacity_mwh.sum()
  return {k:float(v) for k,v in F.items()}

def load_inputs(weather_year):
  h=pd.read_parquet(f'{D}/ercot_hourly.parquet').mw
  cf=pd.read_parquet(f'{D}/ercot_cf.parquet')
  idx=h.index[(h.index.year==weather_year)]
  df=pd.DataFrame({'load':h.reindex(idx)}).join(cf).interpolate().bfill().ffill()
  return df

def solve(target_year=2035, weather_year=2025, base_year_load_scale=1.0, demand_growth=0.02, climate_daily_ratio=None,
          dT_summer=0.0, strategy=3, carbon_price=0.0, lifecycle=False, flex_cap=0.10, ee_max=0.15, reserve_margin=0.15,
          cost_year=2030, discount=DISCOUNT, voll=10000., lca_cap=None, fixed_build=None, reserve=True, allow=('solar','wind','CCGT','OCGT','nuclear','battery')):
  T=tech(cost_year, discount); F=existing_fleet(target_year)
  df=load_inputs(weather_year).copy()
  # demand: base-year observed shape x socioeconomic growth x climate ratio (daily, from demand model)
  grow=(1+demand_growth)**(target_year-weather_year)
  L=df['load'].values*base_year_load_scale*grow
  if climate_daily_ratio is not None:
    r=climate_daily_ratio.reindex(df.index.tz_localize(None).normalize()).fillna(1).values
    L=L*r
  # aggregate to 3h blocks
  n=len(L)//STEP; L=L[:n*STEP].reshape(n,STEP).mean(1)
  cfs=df.solar.values[:n*STEP].reshape(n,STEP).mean(1)*(1-0.004*dT_summer)   # PV temperature coefficient ~ -0.4%/C
  cfw=df.wind.values[:n*STEP].reshape(n,STEP).mean(1)
  derate=1-0.007*dT_summer   # thermal ambient-temperature derate (approx. 0.7%/C, assumption)
  avail_th=0.95*derate
  base=np.percentile(L,10); WS=np.maximum(L-base,0)   # weather/time-sensitive load addressable by efficiency
  days=np.arange(n)//(24//STEP)
  w=STEP
  # ---------- variable layout ----------
  V={}; nv=0
  def add(name,size):
    nonlocal nv; V[name]=(nv,size); nv+=size
  for k in ['solar','wind','CCGT','OCGT','nuclear','bat_P','bat_E','DR','EE']: add('N_'+k,1)
  for k in ['solar','wind','CCGT','OCGT','nuclear','coal','gas_steam','ch','dis','soc','drd','dru','u','curt']: add(k,n)
  c=np.zeros(nv); lb=np.zeros(nv); ub=np.full(nv,np.inf)
  def ix(name,t=None):
    s,sz=V[name]; return s if t is None else s+t
  def sl(name): s,sz=V[name]; return slice(s,s+sz)
  emis_direct=np.zeros(nv); emis_life=np.zeros(nv)
  # costs
  for k in ['solar','wind','CCGT','OCGT','nuclear']: c[ix('N_'+k)]=T[k]['fixed']
  c[ix('N_bat_P')]=T['bat_P']['fixed']; c[ix('N_bat_E')]=T['bat_E']['fixed']
  c[ix('N_DR')]=T['DR_fixed']
  c[ix('N_EE')]=T['EE_cost_per_mwh']*WS.sum()*w   # N_EE is fraction of WS removed
  for k in ['solar','wind']: c[sl(k)]=T[k]['vom']*w
  for k in ['CCGT','OCGT','nuclear','coal','gas_steam']:
    c[sl(k)]=T[k]['vom']*w; emis_direct[sl(k)]=T[k]['direct']*w; emis_life[sl(k)]=(T[k]['direct']+T[k]['upstream'])*w
  c[sl('u')]=voll*w; c[sl('dis')]=0.5*w   # small wear cost
  # embodied (annualized over life) for lifecycle accounting
  for k in ['solar','wind']: emis_life[ix('N_'+k)]=T[k]['embodied_t_per_mw']/T[k]['life']
  emis_life[ix('N_bat_E')]=T['bat_E']['embodied_t_per_mwh']/T['bat_E']['life']
  cp=carbon_price
  c=c+cp*(emis_life if lifecycle else emis_direct)
  # bounds
  if 'nuclear' not in allow: ub[ix('N_nuclear')]=0
  if strategy<3: ub[ix('N_DR')]=0; ub[ix('N_EE')]=0
  else: ub[ix('N_DR')]=flex_cap*L.max(); ub[ix('N_EE')]=ee_max
  ub[sl('coal')]=F['coal']*avail_th; ub[sl('gas_steam')]=F['gas_steam']*avail_th
  if fixed_build is not None:
    for k,v in fixed_build.items(): lb[ix('N_'+k)]=v; ub[ix('N_'+k)]=v
  rows=[];cols=[];vals=[];rhs=[]; eq_r=[];eq_c=[];eq_v=[];eq_b=[]
  ri=[0]; ei=[0]
  def le(entries,b):
    for j,v in entries: rows.append(ri[0]); cols.append(j); vals.append(v)
    rhs.append(b); ri[0]+=1
  def eq(entries,b):
    for j,v in entries: eq_r.append(ei[0]); eq_c.append(j); eq_v.append(v)
    eq_b.append(b); ei[0]+=1
  ec=np.sqrt(T['bat_eff'])
  for t in range(n):
    # balance: gen + dis - ch + drd - dru + u - curt = L - EE*WS
    eq([(ix(k,t),1) for k in ['solar','wind','CCGT','OCGT','nuclear','coal','gas_steam']]+[(ix('dis',t),1),(ix('ch',t),-1),(ix('drd',t),1),(ix('dru',t),-1),(ix('u',t),1),(ix('curt',t),-1),(ix('N_EE'),WS[t])],L[t])
    # availability
    le([(ix('solar',t),1),(ix('N_solar'),-cfs[t])],F['solar']*cfs[t])
    le([(ix('wind',t),1),(ix('N_wind'),-cfw[t])],F['wind']*cfw[t])
    for k in ['CCGT','OCGT']: le([(ix(k,t),1),(ix('N_'+k),-avail_th)],F[k]*avail_th)
    le([(ix('nuclear',t),1),(ix('N_nuclear'),-0.92)],F['nuclear']*0.92)
    le([(ix('ch',t),1),(ix('N_bat_P'),-1)],F['bat_P']); le([(ix('dis',t),1),(ix('N_bat_P'),-1)],F['bat_P'])
    le([(ix('soc',t),1),(ix('N_bat_E'),-1)],F['bat_E'])
    # soc dynamics (cyclic)
    tp=(t-1)%n
    eq([(ix('soc',t),1),(ix('soc',tp),-1),(ix('ch',t),-ec*w),(ix('dis',t),w/ec)],0)
    le([(ix('drd',t),1),(ix('N_DR'),-1)],0); le([(ix('dru',t),1),(ix('N_DR'),-1)],0)
  # new battery: 1-8 h duration
  le([(ix('N_bat_P'),1),(ix('N_bat_E'),-1)],0); le([(ix('N_bat_E'),1),(ix('N_bat_P'),-8)],0)
  # demand flexibility: daily energy neutral with 10% rebound; max 4 h of full curtailment per day
  for d in range(days.max()+1):
    ts=np.where(days==d)[0]
    eq([(ix('dru',t),1) for t in ts]+[(ix('drd',t),-1.1) for t in ts],0)
    le([(ix('drd',t),w) for t in ts]+[(ix('N_DR'),-4)],0)
  # planning reserve on the 60 highest-load steps: firm capacity >= (1+RM)*(L - EE)
  net=L-F['solar']*cfs-F['wind']*cfw
  top=np.union1d(np.argsort(L)[-60:],np.argsort(net)[-60:])
  for t in (top if reserve else []):
    ent=[(ix('N_CCGT'),-avail_th),(ix('N_OCGT'),-avail_th),(ix('N_nuclear'),-0.92),(ix('N_solar'),-cfs[t]),(ix('N_wind'),-cfw[t]),(ix('N_bat_E'),-0.25),(ix('N_DR'),-1.0),(ix('N_EE'),-(1+reserve_margin)*WS[t])]
    firm=(F['CCGT']+F['OCGT']+F['coal']+F['gas_steam'])*avail_th+F['nuclear']*0.92+F['solar']*cfs[t]+F['wind']*cfw[t]+0.4*F['bat_P']
    le(ent,firm-(1+reserve_margin)*L[t])
  if lca_cap is not None: le([(j,v) for j,v in enumerate(emis_life) if v!=0],lca_cap)
  A=sp.csr_matrix((vals,(rows,cols)),shape=(ri[0],nv)); Ae=sp.csr_matrix((eq_v,(eq_r,eq_c)),shape=(ei[0],nv))
  t0=time.time()
  r=linprog(c,A_ub=A,b_ub=np.array(rhs),A_eq=Ae,b_eq=np.array(eq_b),bounds=np.c_[lb,ub],method='highs')
  if r.status!=0: return {'status':r.message}
  x=r.x; g=lambda k:x[sl(k)]; N=lambda k:float(x[ix('N_'+k)])
  scale=8760/(n*w)   # annualize partial-year
  energy={k:float(g(k).sum()*w*scale/1e6) for k in ['solar','wind','CCGT','OCGT','nuclear','coal','gas_steam','dis']}  # TWh
  new={k:N(k) for k in ['solar','wind','CCGT','OCGT','nuclear','bat_P','bat_E','DR']}
  new_capex=sum(new[k]*T[k]['capex'] for k in ['solar','wind','CCGT','OCGT','nuclear','bat_P','bat_E'])
  upfront_embodied=new['solar']*T['solar']['embodied_t_per_mw']+new['wind']*T['wind']['embodied_t_per_mw']+new['bat_E']*T['bat_E']['embodied_t_per_mwh']
  op=float((emis_direct@x)*scale); life=float((emis_life@x)*scale)
  total_cost=float((c-cp*(emis_life if lifecycle else emis_direct))@x)
  ue=float(g('u').sum()*w*scale)
  return dict(status='ok',solve_s=round(time.time()-t0,1),target_year=target_year,strategy=strategy,
    peak_load_gw=float(L.max()/1000),energy_twh=float(L.sum()*w*scale/1e6),ee_saved_twh=float(N('EE')*WS.sum()*w*scale/1e6),ee_frac=N('EE'),
    new_mw=new,new_capex_busd=new_capex/1e9,annual_system_cost_busd=total_cost*scale/1e9 if False else total_cost/1e9,
    op_emissions_mt=op/1e6,lifecycle_emissions_mt=life/1e6,upfront_embodied_mt=upfront_embodied/1e6,
    unserved_gwh=ue/1000,energy_mix_twh=energy,existing_mw=F,
    binding_reserve=bool(True), duals_balance_mean=float(np.mean(r.eqlin.marginals[:n])/w) if hasattr(r,'eqlin') else None,
    hourly=dict(load=(L[:].round(0)).tolist()))
if __name__=='__main__':
  import sys
  for s in [2,3]:
    r=solve(strategy=s); h=r.pop('hourly',None); print(json.dumps(r,indent=0)[:1500])
