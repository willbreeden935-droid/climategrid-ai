"""Step 4: CMIP6 (NASA NEX-GDDP) monthly temperature deltas for the ERCOT station cells -> climate-adjusted demand.
Delta method: delta(model,scenario,month) = mean of 6 sampled years 2045-2054 minus mean of 6 sampled years 2005-2014; warming relative to the
observed 2016-2025 weather is interpolated linearly: delta_Y = delta * (Y-2020)/40 (assumption, documented)."""
import pandas as pd, numpy as np, glob, os, json, pickle, sys
sys.path.insert(0,os.path.dirname(__file__))
D=os.path.expanduser("~/data"); OUT=os.path.expanduser("~/cg/out")
recs=[]
for f in glob.glob(f"{D}/cmip6/*.csv"):
  m,s,v,y=os.path.basename(f)[:-4].split('_')
  x=pd.read_csv(f,index_col=0); x.index=pd.Index([str(i)[:10] for i in x.index])
  x['month']=[int(i[5:7]) for i in x.index]; mm=x.groupby('month').mean().mean(axis=1)
  for mo,val in mm.items(): recs.append((m,s,int(y),mo,val))
r=pd.DataFrame(recs,columns=['model','scen','year','month','t'])
base=r[r.scen=='historical'].groupby(['model','month']).t.mean()
deltas={}
for s in ['ssp245','ssp585']:
  fut=r[r.scen==s].groupby(['model','month']).t.mean()
  deltas[s]=(fut-base).unstack()   # model x month
  print(s,deltas[s].mean(axis=1).round(2).to_dict())
# demand model
exec(open(os.path.join(os.path.dirname(__file__),'demand_model.py')).read().split("X=feats(df,df.index)")[0])
M=pickle.load(open(f"{D}/models.pkl",'rb'))['out']
w=df[['tmean','tmax','tmin']].copy(); w=w[(w.index>='2016-01-01')&(w.index<'2026-01-01')]
def predict(wx,target):
  # ensemble of gradient boosting (C) and weather regression (B); trees cannot extrapolate beyond observed
  # temperatures, the regression can, so the mean is used. Trend held fixed => pure weather effect.
  X=feats(wx,wx.index); Xc=X.drop(columns=['trend']); X['trend']=5.5
  return 0.5*np.exp(M[target]['mC'].predict(Xc))+0.5*np.exp(M[target]['mB'].predict(X))
basel={t:predict(w,t) for t in ['load_mwh','peak_mw']}
def summarize(pl,pp,idx):
  s=pd.DataFrame({'e':pl,'p':pp},index=idx); yr=s.groupby(s.index.year)
  return yr.e.sum(), yr.p.max()
bE,bP=summarize(basel['load_mwh'],basel['peak_mw'],w.index)
res={'deltas_c':{s:{m:[round(v,2) for v in deltas[s].loc[m].values] for m in deltas[s].index} for s in deltas},'scen':{}}
ratio2025={}
for s in deltas:
  for Y in [2030,2035,2040,2050]:
    f=(Y-2020)/40; per_model=[]
    for m in deltas[s].index:
      dm=deltas[s].loc[m]*f; wx=w.copy(); add=wx.index.month.map(dm).values
      for c in ['tmean','tmax','tmin']: wx[c]=wx[c]+add
      pe=predict(wx,'load_mwh'); pp=predict(wx,'peak_mw')
      E,P=summarize(pe,pp,w.index)
      per_model.append({'energy_pct':float((E/bE-1).mean()*100),'peak_pct_mean':float((P/bP-1).mean()*100),
        'peak_1in10_pct':float((np.percentile(P,90)/np.percentile(bP,90)-1)*100),'dT_jja':float(dm[[6,7,8]].mean()),'dT_ann':float(dm.mean())})
      if Y in (2035,2050):
        rr=pd.Series(pe/basel['load_mwh'],index=w.index); rr=rr[rr.index.year==2025]
        ratio2025.setdefault(f'{s}_{Y}',[]).append(rr)
    pm=pd.DataFrame(per_model)
    res['scen'][f'{s}_{Y}']={k:{'mean':round(pm[k].mean(),2),'min':round(pm[k].min(),2),'max':round(pm[k].max(),2)} for k in pm.columns}
for k,v in ratio2025.items(): pd.concat(v,axis=1).mean(axis=1).to_frame('r').to_csv(f"{D}/climate_ratio_{k}.csv")
res['models']=list(deltas['ssp245'].index); res['baseline_years']='2016-2025 observed weather'
json.dump(res,open(f"{OUT}/climate.json",'w'),indent=1)
print(json.dumps(res['scen'],indent=0)[:3000])
