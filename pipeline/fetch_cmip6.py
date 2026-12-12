"""Pull NASA NEX-GDDP-CMIP6 daily tas/tasmax at the 4 ERCOT weather-station grid cells.
Chunking is one global day per chunk, so each year-file is read in full (~250 MB) and reduced to 4 points."""
import subprocess, fsspec, xarray as xr, pandas as pd, numpy as np, json, sys, os, concurrent.futures as cf
B="https://nex-gddp-cmip6.s3.us-west-2.amazonaws.com/NEX-GDDP-CMIP6"
PTS={"IAH":(29.98,-95.36),"DFW":(32.90,-97.02),"SAT":(29.53,-98.47),"AUS":(30.18,-97.68)}
MODELS=["ACCESS-CM2","MPI-ESM1-2-HR","MIROC6"]
JOBS=[]
for m in MODELS:
  for v in ["tas"]:
    for y in [2005,2006,2008,2010,2012,2014]: JOBS.append((m,"historical",v,y))
    for s in ["ssp245","ssp585"]:
      for y in [2045,2046,2048,2050,2052,2054]: JOBS.append((m,s,v,y))
OUT=os.path.expanduser("~/data/cmip6"); os.makedirs(OUT,exist_ok=True)
def run(j):
  m,s,v,y=j; fn=f"{OUT}/{m}_{s}_{v}_{y}.csv"
  if os.path.exists(fn): return fn
  variant="r1i1p1f2" if m in() else "r1i1p1f1"
  for suf in ["_v2.0",""]:
    u=f"{B}/{m}/{s}/{variant}/{v}/{v}_day_{m}_{s}_{variant}_gn_{y}{suf}.nc"
    try:
      tmp=f"{OUT}/tmp_{m}_{s}_{v}_{y}.nc"
      r=subprocess.run(["curl","-sfS","-o",tmp,u]);
      if r.returncode: raise Exception('curl %d'%r.returncode)
      ds=xr.open_dataset(tmp,engine='h5netcdf'); break
    except Exception as e: err=e; ds=None
  if ds is None: return f"FAIL {j} {err}"
  lat=xr.DataArray([p[0] for p in PTS.values()],dims='p'); lon=xr.DataArray([p[1]%360 for p in PTS.values()],dims='p')
  a=ds[v].sel(lat=lat,lon=lon,method='nearest').values-273.15
  df=pd.DataFrame(a,columns=list(PTS),index=pd.to_datetime([str(t)[:10] for t in ds.time.values])); df.to_csv(fn); ds.close(); os.remove(tmp); return fn
with cf.ThreadPoolExecutor(4) as ex:
  for r in ex.map(run,JOBS): print(r,flush=True)
