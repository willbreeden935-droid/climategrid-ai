"""NASA NEX-GDDP-CMIP6 daily mean temperature (tas) at the grid cell of every weather station in regions.py.
Same sample as the Texas build: 3 models x (6 historical years 2005-2014 + 6 years 2045-2054 under SSP2-4.5 and SSP5-8.5).
Each file is one global year (~250 MB), downloaded whole, reduced to the station cells and deleted."""
import concurrent.futures as cf
import os
import subprocess
import sys

import pandas as pd
import xarray as xr

sys.path.insert(0, os.path.dirname(__file__))
from regions import station_coords  # noqa: E402

B = "https://nex-gddp-cmip6.s3.us-west-2.amazonaws.com/NEX-GDDP-CMIP6"
PTS = station_coords()
MODELS = ["ACCESS-CM2", "MPI-ESM1-2-HR", "MIROC6"]
JOBS = []
for m in MODELS:
    for y in [2005, 2006, 2008, 2010, 2012, 2014]:
        JOBS.append((m, "historical", "tas", y))
    for s in ["ssp245", "ssp585"]:
        for y in [2045, 2046, 2048, 2050, 2052, 2054]:
            JOBS.append((m, s, "tas", y))
OUT = os.path.expanduser("~/data/cmip6n")
os.makedirs(OUT, exist_ok=True)


def run(j):
    m, s, v, y = j
    fn = f"{OUT}/{m}_{s}_{v}_{y}.csv"
    if os.path.exists(fn):
        return fn
    tmp = f"{OUT}/tmp_{m}_{s}_{v}_{y}.nc"
    ds = None
    err = None
    for suf in ["_v2.0", ""]:
        u = f"{B}/{m}/{s}/r1i1p1f1/{v}/{v}_day_{m}_{s}_r1i1p1f1_gn_{y}{suf}.nc"
        r = subprocess.run(["curl", "-sfS", "--retry", "4", "-o", tmp, u])
        if r.returncode == 0:
            ds = xr.open_dataset(tmp, engine="h5netcdf")
            break
        err = f"curl {r.returncode}"
    if ds is None:
        return f"FAIL {j} {err}"
    lat = xr.DataArray([p[0] for p in PTS.values()], dims="p")
    lon = xr.DataArray([p[1] % 360 for p in PTS.values()], dims="p")
    a = ds[v].sel(lat=lat, lon=lon, method="nearest").values - 273.15
    df = pd.DataFrame(a, columns=list(PTS), index=[str(t)[:10] for t in ds.time.values])
    df.round(3).to_csv(fn)
    ds.close()
    os.remove(tmp)
    return fn


if __name__ == "__main__":
    with cf.ThreadPoolExecutor(4) as ex:
        for r in ex.map(run, JOBS):
            print(r, flush=True)
