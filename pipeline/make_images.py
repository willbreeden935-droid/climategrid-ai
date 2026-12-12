"""Data-driven imagery for the website (all from project data)."""
import numpy as np, matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt, pandas as pd, os, glob
from matplotlib.colors import LinearSegmentedColormap
G=os.path.expanduser("~/data/gw"); S=os.path.expanduser("~/cg/site/img"); os.makedirs(S,exist_ok=True)
h=[np.load(f"{G}/historical_tas_{y}.npz") for y in [2006,2010,2014]]; f=[np.load(f"{G}/ssp245_tas_{y}.npz") for y in [2046,2050,2054]]
dA=np.mean([x['ann'] for x in f],0)-np.mean([x['ann'] for x in h],0); lat=h[0]['lat']; lon=h[0]['lon']
# roll to -180..180
i=np.argmax(lon>180); dA=np.roll(dA,-i,axis=1); lon=np.roll(np.where(lon>180,lon-360,lon),-i)
from scipy.ndimage import zoom, gaussian_filter
mask=np.isnan(dA); z=np.where(mask,0,dA); z=gaussian_filter(z,0.6); m=gaussian_filter((~mask).astype(float),0.6)
dA=zoom(z/np.maximum(m,1e-6),6,order=3)*(zoom(m,6,order=1)>0.45); dA[zoom(m,6,order=1)<=0.45]=np.nan
lat=np.linspace(lat.min(),lat.max(),dA.shape[0]); lon=np.linspace(lon.min(),lon.max(),dA.shape[1])
cm=LinearSegmentedColormap.from_list('heat',['#06121f','#0b3a5c','#1f7a8c','#f2bd3b','#ff6f59','#ffe3d6'])
fig=plt.figure(figsize=(16,7.2),dpi=110); ax=fig.add_axes([0,0,1,1]); fig.patch.set_facecolor('#050b14'); ax.set_facecolor('#050b14')
ax.imshow(np.clip(dA,0,3.2),origin='lower',extent=[lon.min(),lon.max(),lat.min(),lat.max()],cmap=cm,interpolation='bicubic',aspect='auto',vmin=0,vmax=3.2)
ax.set_xlim(-180,180); ax.set_ylim(-58,84); ax.axis('off')
fig.savefig(f"{S}/warming.jpg",facecolor='#050b14',pil_kwargs={'quality':82}); plt.close(fig)
# stripes: ERCOT daily peak demand 2016-2025, deviation from 30-day centred trend? use raw peak, coloured
d=pd.read_csv(os.path.expanduser('~/data/ercot_daily.csv'),index_col=0,parse_dates=True)
d=d[(d.index>='2016-01-01')&(d.index<'2026-01-01')]
v=(d.tmax.values)
fig=plt.figure(figsize=(16,3),dpi=100); ax=fig.add_axes([0,0,1,1])
cm2=LinearSegmentedColormap.from_list('t',['#0b3a5c','#2f6fb0','#9cc9d9','#f5efe0','#f2bd3b','#ff6f59','#b3271a'])
ax.imshow(v[None,:],aspect='auto',cmap=cm2,vmin=0,vmax=40,interpolation='nearest'); ax.axis('off')
fig.savefig(f"{S}/stripes.png"); plt.close(fig)
print(os.listdir(S),[os.path.getsize(f"{S}/{x}") for x in os.listdir(S)])
