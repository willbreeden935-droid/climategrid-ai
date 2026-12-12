"""Step 1: observed ERCOT daily load (EIA-930 via PUDL) + observed daily temperature (NOAA GHCN-Daily, 4 stations)."""
import pandas as pd, numpy as np, os
D=os.path.expanduser("~/data")
o=pd.read_parquet(f"{D}/ops.parquet",columns=['balancing_authority_code_eia','datetime_utc','demand_adjusted_mwh','demand_reported_mwh'])
e=o[o.balancing_authority_code_eia=='ERCO'].copy()
e['t']=pd.to_datetime(e.datetime_utc).dt.tz_localize('UTC').dt.tz_convert('US/Central')
e=e.set_index('t').sort_index()
h=e['demand_adjusted_mwh']
h.to_frame('mw').to_parquet(f"{D}/ercot_hourly.parquet")
d=pd.DataFrame({'load_mwh':h.resample('D').sum(),'peak_mw':h.resample('D').max(),'n':h.resample('D').count()})
d=d[d.n>=23]; d.index=d.index.tz_localize(None)
import glob
frames=[]
for f in glob.glob(f"{D}/ghcnpq_*.parquet"):
  x=pd.read_parquet(f); x['ELEMENT']='TMAX' if '_TMAX_' in f else 'TMIN'; frames.append(x)
pq=pd.concat(frames); pq['DATE']=pq.DATE.astype(str)
st={}
for s in ['USW00012960','USW00003927','USW00012921','USW00013904']:
  g=pd.read_csv(f"{D}/ghcn_{s}.csv",dtype=str,low_memory=False)[["DATE","ELEMENT","DATA_VALUE","Q_FLAG"]]
  g=pd.concat([g[g.DATE<'20250101'],pq[pq.ID==s][["DATE","ELEMENT","DATA_VALUE","Q_FLAG"]]])
  g["DATA_VALUE"]=g.DATA_VALUE.astype(float)
  g=g[g.ELEMENT.isin(['TMAX','TMIN'])&g.Q_FLAG.isna()]
  g['DATE']=pd.to_datetime(g.DATE); g=g[g.DATE>='2015-01-01']
  st[s]=g.pivot_table(index='DATE',columns='ELEMENT',values='DATA_VALUE')/10
tmax=pd.concat({k:v.TMAX for k,v in st.items()},axis=1).mean(axis=1)
tmin=pd.concat({k:v.TMIN for k,v in st.items()},axis=1).mean(axis=1)
w=pd.DataFrame({'tmax':tmax,'tmin':tmin}); w['tmean']=(w.tmax+w.tmin)/2
df=d.join(w,how='inner').dropna()
df.to_csv(f"{D}/ercot_daily.csv")
print(df.describe()); print(df.index.min(),df.index.max(),len(df))
