"""Global screening layer: Our World in Data energy dataset (Ember + Energy Institute). Latest year per country."""
import pandas as pd, numpy as np, json, os
D=os.path.expanduser("~/data"); OUT=os.path.expanduser("~/cg/out")
o=pd.read_csv(f"{D}/owid.csv"); o=o[o.iso_code.notna()&(o.iso_code.str.len()==3)]
rows=[]
for iso,g in o.groupby('iso_code'):
  g=g.set_index('year')
  d=g.electricity_demand.dropna()
  if len(d)<11: continue
  y=d.index.max(); 
  if y<2022: continue
  cagr=(d[y]/d[y-10])**(1/10)-1 if d[y-10]>0 else np.nan
  ci=g.carbon_intensity_elec.dropna(); fs=g.fossil_share_elec.dropna(); pc=g.electricity_demand_per_capita.dropna(); rs=g.renewables_share_elec.dropna()
  rows.append(dict(iso=iso,name=g.country.iloc[-1],year=int(y),demand_twh=round(float(d[y]),1),cagr10=round(float(cagr*100),2),
    per_capita_kwh=round(float(pc.iloc[-1])) if len(pc) else None,carbon_g_kwh=round(float(ci.iloc[-1])) if len(ci) else None,
    fossil_share=round(float(fs.iloc[-1]),1) if len(fs) else None,renew_share=round(float(rs.iloc[-1]),1) if len(rs) else None))
df=pd.DataFrame(rows); print(len(df)); print(df.sort_values('demand_twh').tail(5))
json.dump(df.to_dict('records'),open(f"{OUT}/global.json",'w'))
