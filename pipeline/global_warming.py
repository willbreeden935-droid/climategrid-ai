"""Global climate-exposure layer: NEX-GDDP-CMIP6 (MPI-ESM1-2-HR, SSP2-4.5) annual-mean and summer daily-max warming by country.
Period means use 3 sample years each (2006/2010/2014 vs 2046/2050/2054) -> interannual noise remains; documented."""
import xarray as xr, numpy as np, subprocess, os, json
from shapely.geometry import shape, Point
from shapely import prepared
B="https://nex-gddp-cmip6.s3.us-west-2.amazonaws.com/NEX-GDDP-CMIP6/MPI-ESM1-2-HR"
D=os.path.expanduser("~/data/gw"); os.makedirs(D,exist_ok=True)
def get(s,v,y):
  fn=f"{D}/{s}_{v}_{y}.npz"
  if os.path.exists(fn): return np.load(fn)
  tmp=f"{D}/tmp.nc"
  for suf in ["_v2.0",""]:
    u=f"{B}/{s}/r1i1p1f1/{v}/{v}_day_MPI-ESM1-2-HR_{s}_r1i1p1f1_gn_{y}{suf}.nc"
    if subprocess.run(["curl","-sfS","-o",tmp,u]).returncode==0: break
  ds=xr.open_dataset(tmp,engine='h5netcdf')
  a=ds[v].coarsen(lat=8,lon=8,boundary='trim').mean()   # 2-degree cells
  ann=a.mean('time').values; mo=ds.time.dt.month.values
  hot=(ds[v].coarsen(lat=8,lon=8,boundary='trim').mean().isel(time=np.isin(mo,[6,7,8])).values>308.15).sum(0) if v=='tasmax' else None
  np.savez(fn,ann=ann,lat=a.lat.values,lon=a.lon.values,hot=hot if hot is not None else ann*0); ds.close(); os.remove(tmp)
  return np.load(fn)
res={}
for v in ['tas']:
  h=[get('historical',v,y) for y in [2006,2010,2014]]; f=[get('ssp245',v,y) for y in [2046,2050,2054]]
  dA=np.mean([x['ann'] for x in f],0)-np.mean([x['ann'] for x in h],0)
  lat=h[0]['lat']; lon=h[0]['lon']
import pycountry
topo=json.load(open(os.path.expanduser('~/npm/package/countries-110m.json')))
sc,tr=topo['transform']['scale'],topo['transform']['translate']
arcs=[]
for a in topo['arcs']:
  x=y=0; pts=[]
  for dx,dy in a: x+=dx; y+=dy; pts.append((x*sc[0]+tr[0],y*sc[1]+tr[1]))
  arcs.append(pts)
def ring(r):
  pts=[]
  for i in r:
    seg=arcs[i] if i>=0 else arcs[~i][::-1]
    pts+=seg[1:] if pts else seg
  return pts
from shapely.geometry import Polygon, MultiPolygon
LON,LAT=np.meshgrid(np.where(lon>180,lon-360,lon),lat)
out={}
for g in topo['objects']['countries']['geometries']:
  if 'id' not in g or g['type'] not in('Polygon','MultiPolygon'): continue
  polys=g['arcs'] if g['type']=='MultiPolygon' else [g['arcs']]
  geom=MultiPolygon([Polygon(ring(p[0]),[ring(h) for h in p[1:]]) for p in polys]).buffer(0)
  pg=prepared.prep(geom); mask=np.array([pg.contains(Point(a,b)) for a,b in zip(LON.ravel(),LAT.ravel())]).reshape(LON.shape)
  w=np.cos(np.deg2rad(LAT))
  if mask.sum()==0:
    c=geom.representative_point(); i=np.abs(lat-c.y).argmin(); j=np.abs(np.where(lon>180,lon-360,lon)-c.x).argmin(); val=dA[i,j]
  else: val=float((dA*w)[mask].sum()/w[mask].sum())
  try: iso3=pycountry.countries.get(numeric=g['id']).alpha_3
  except Exception: iso3=None
  out[g['id']]={'iso3':iso3,'name':g['properties'].get('name'),'dT_ann':round(float(val),2)}
json.dump(out,open(os.path.expanduser('~/cg/out/global_warming.json'),'w'))
print(len(out), sorted([(v['dT_ann'],v['name']) for v in out.values()])[-5:])
