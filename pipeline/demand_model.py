"""Step 2: climate-adjusted daily demand models for ERCOT + out-of-sample validation.
Model A (conventional): log-load ~ trend + month x weekday (no weather)
Model B (weather regression): log-load ~ trend + piecewise temperature splines + calendar
Model C (gradient boosting): LightGBM on weather + calendar, applied to the detrended target from B
Train: 2015-07..2023-12, Test: 2024-01..latest. Peak (daily max MW) modelled the same way."""
import pandas as pd, numpy as np, json, os, lightgbm as lgb
from sklearn.linear_model import Ridge
from pandas.tseries.holiday import USFederalHolidayCalendar
D=os.path.expanduser("~/data"); OUT=os.path.expanduser("~/cg/out"); os.makedirs(OUT,exist_ok=True)
df=pd.read_csv(f"{D}/ercot_daily.csv",index_col=0,parse_dates=True)
hol=USFederalHolidayCalendar().holidays(df.index.min(),df.index.max())
KN=[0,5,10,15,20,25,28,31]  # deg C knots for piecewise-linear temperature response
def feats(w,idx):
  X=pd.DataFrame(index=idx)
  X['trend']=(idx-pd.Timestamp('2020-01-01')).days/365.25
  t=w['tmean']; tl=t.shift(1).bfill(); tm=w['tmax']; tn=w['tmin']
  for k in KN: X[f'tm_{k}']=np.maximum(t-k,0)
  for k in [30,33,36,39]: X[f'tx_{k}']=np.maximum(tm-k,0)
  for k in [0,-5]: X[f'tn_{k}']=np.maximum(k-tn,0)
  X['tlag']=tl; X['cdd']=np.maximum(t-18.3,0); X['hdd']=np.maximum(18.3-t,0)
  X['cdd_lag']=np.maximum(tl-18.3,0); X['hdd_lag']=np.maximum(18.3-tl,0)
  for d in range(6): X[f'dow{d}']=(idx.dayofweek==d)*1.
  X['hol']=idx.isin(hol)*1.
  X['sdoy']=np.sin(2*np.pi*idx.dayofyear/365.25); X['cdoy']=np.cos(2*np.pi*idx.dayofyear/365.25)
  return X
X=feats(df,df.index)
uri=(df.index>='2021-02-10')&(df.index<='2021-02-20')  # Winter Storm Uri: load shed => observed demand is not true demand
tr=(df.index<'2024-01-01')&~uri; te=df.index>='2024-01-01'
res={}
def mape(a,b): return float(np.mean(np.abs(a-b)/a)*100)
out={}
for target in ['load_mwh','peak_mw']:
  y=np.log(df[target])
  # A conventional
  XA=pd.get_dummies(pd.DataFrame({'m':df.index.month.astype(str)+'_'+(df.index.dayofweek>=5).astype(str)},index=df.index)).astype(float)
  XA['trend']=X.trend; XA['hol']=X.hol
  mA=Ridge(alpha=1e-3).fit(XA[tr],y[tr]); pA=np.exp(mA.predict(XA))
  # B weather regression
  mB=Ridge(alpha=1e-3).fit(X[tr],y[tr]); pB=np.exp(mB.predict(X))
  # C GBM on detrended target
  tcoef=mB.coef_[list(X.columns).index('trend')]
  yd=y-tcoef*X.trend
  Xc=X.drop(columns=['trend'])
  mC=lgb.LGBMRegressor(n_estimators=600,learning_rate=0.03,num_leaves=15,min_child_samples=20,subsample=0.8,subsample_freq=1,colsample_bytree=0.8,verbose=-1).fit(Xc[tr],yd[tr])
  pC=np.exp(mC.predict(Xc)+tcoef*X.trend)
  a=df[target]
  # weather-only skill: rescale each prediction so its test-year mean matches observed (removes growth-trend error)
  def lvl(p):
    q=p.copy()
    for yr in sorted(set(df.index[te].year)):
      m=te&(df.index.year==yr); q[m]=p[m]*a[m].mean()/p[m].mean()
    return q
  hot=df.tmax>=df.tmax[tr].quantile(.95); cold=df.tmin<=df.tmin[tr].quantile(.05)
  r={}
  for nm,p in [('A_conventional',pA),('B_weather_regression',pB),('C_gradient_boosting',pC)]:
    p=pd.Series(p,index=df.index); pl=lvl(p)
    r[nm]={'train_mape':mape(a[tr],p[tr]),'test_mape':mape(a[te],p[te]),'test_mape_level_adjusted':mape(a[te],pl[te]),
           'test_hot_mape_level_adjusted':mape(a[te&hot],pl[te&hot]),'test_cold_mape_level_adjusted':mape(a[te&cold],pl[te&cold]),
           'test_bias_pct':float((p[te].mean()/a[te].mean()-1)*100),'n_test':int(te.sum()),'n_hot':int((te&hot).sum()),'n_cold':int((te&cold).sum())}
  res[target]=r
  out[target]={'mB':mB,'mC':mC,'tcoef':float(tcoef),'pB':pB,'pC':pC}
  print(target,json.dumps(r,indent=1))
  print('annual trend (log/yr):',tcoef, ' => %.2f%%/yr'%((np.exp(tcoef)-1)*100))
# SHAP-style attribution for GBM (TreeSHAP via LightGBM pred_contrib)
mC=out['peak_mw']['mC']; Xc=X.drop(columns=['trend'])
contrib=mC.predict(Xc[te],pred_contrib=True)
cols=list(Xc.columns)+['bias']
imp=pd.Series(np.abs(contrib).mean(0),index=cols).drop('bias')
groups={'Daily mean temperature (incl. lag)':[c for c in cols if c.startswith('tm_') or c in('tlag','cdd','hdd','cdd_lag','hdd_lag')],
        'Extreme daytime heat (Tmax above 30-39 C)':[c for c in cols if c.startswith('tx_')],
        'Extreme cold (Tmin below 0/-5 C)':[c for c in cols if c.startswith('tn_')],
        'Day of week and holidays':[c for c in cols if c.startswith('dow') or c=='hol'],
        'Season (day of year)':['sdoy','cdoy']}
shap_groups={k:float(imp[[c for c in v if c in imp.index]].sum()) for k,v in groups.items()}
tot=sum(shap_groups.values()); shap_groups={k:round(v/tot*100,1) for k,v in shap_groups.items()}
print(shap_groups)
# temperature response curve (model B, energy) at trend=2025, weekday
grid=np.arange(-8,36,1.0)
def curve(key,model,tc=None):
  rows=[]
  for t in grid:
    w=pd.DataFrame({'tmean':[t]*3,'tmax':[t+6]*3,'tmin':[t-6]*3},index=pd.date_range('2025-07-01',periods=3))
    XX=feats(w,w.index).iloc[[1]]; XX['trend']=5.5
    for d in range(6): XX[f'dow{d}']=1. if d==2 else 0.
    rows.append(float(np.exp(model.predict(XX)[0])))
  return rows
resp={'temp_c':grid.tolist(),'peak_mw':curve('peak_mw',out['peak_mw']['mB']),'load_gwh':[v/1000 for v in curve('load_mwh',out['load_mwh']['mB'])]}
import pickle
pickle.dump({'out':out,'feats_src':open(__file__).read()},open(f"{D}/models.pkl",'wb'))
# daily series for chart (test period, peak)
te_df=pd.DataFrame({'date':df.index[te].strftime('%Y-%m-%d'),'obs':df.peak_mw[te].round(0),'gbm':np.round(out['peak_mw']['pC'][te],0),'reg':np.round(out['peak_mw']['pB'][te],0),'tmax':df.tmax[te].round(1)})
json.dump({'validation':res,'shap_groups_peak':shap_groups,'response':resp,'test_series':te_df.to_dict('list'),
  'trend_pct_per_year':{k:float((np.exp(out[k]['tcoef'])-1)*100) for k in out},
  'span':[str(df.index.min().date()),str(df.index.max().date())],'n_days':len(df)},open(f"{OUT}/demand_model.json",'w'))
