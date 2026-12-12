"""Step 3: hourly solar & wind capacity factors for ERCOT = EIA-930 hourly generation / EIA-860 installed capacity (by operating month)."""
import pandas as pd, numpy as np, os
D=os.path.expanduser("~/data")
g=pd.read_parquet(f'{D}/gens.parquet',columns=['plant_id_eia','generator_id','balancing_authority_code_eia','report_date','fuel_type_code_pudl','technology_description','capacity_mw','generator_operating_date','generator_retirement_date','operational_status','energy_storage_capacity_mwh'])
g['report_date']=pd.to_datetime(g.report_date)
last=g[(g.balancing_authority_code_eia=='ERCO')&(g.report_date==g.report_date.max())&(g.operational_status!='proposed')]
months=pd.date_range('2018-01-01','2026-12-01',freq='MS')
cap={}
for f in ['solar','wind']:
  s=last[last.fuel_type_code_pudl==f]
  od=pd.to_datetime(s.generator_operating_date); rd=pd.to_datetime(s.generator_retirement_date)
  cap[f]=pd.Series([s.capacity_mw[(od<=m)&((rd.isna())|(rd>m))].sum() for m in months],index=months)
st=last[last.technology_description.str.contains('Batter',na=False)]
cap['battery_mw']=float(st.capacity_mw.sum()); cap['battery_mwh']=float(st.energy_storage_capacity_mwh.sum())
x=pd.read_parquet(f'{D}/gen.parquet'); x=x[x.balancing_authority_code_eia=='ERCO']
x['t']=pd.to_datetime(x.datetime_utc).dt.tz_localize('UTC').dt.tz_convert('US/Central')
p=x.pivot_table(index='t',columns='generation_energy_source',values='net_generation_adjusted_mwh',aggfunc='sum')
p.columns=p.columns.astype(str); p=p.fillna(0)
for f in ['solar','wind']: p[f]=p[[c for c in p.columns if c.startswith(f)]].sum(axis=1)
p.to_parquet(f'{D}/ercot_gen_by_source.parquet')
cf=pd.DataFrame(index=p.index)
mi=p.index.tz_localize(None).to_period('M').to_timestamp()
for f in ['solar','wind']:
  c=cap[f].reindex(mi).values
  cf[f]=(p[f].clip(lower=0).values/c)
cf=cf.clip(0,1)
cf.to_parquet(f'{D}/ercot_cf.parquet')
print(cf.groupby(cf.index.year).mean().round(3))
print('battery',cap['battery_mw'],cap['battery_mwh'])
print(pd.DataFrame(cap['solar']).join(cap['wind'].rename('wind')).iloc[::12])
