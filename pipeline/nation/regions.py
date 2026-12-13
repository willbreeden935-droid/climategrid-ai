"""The 13 EIA-930 regions of the Lower 48 (EIA's own region codes, read from PUDL core_eia__codes_balancing_authorities)
plus a Lower-48 total. Weather stations are NOAA GHCN-Daily first-order airport stations near each region's main load centres.

Balancing authorities are assigned to regions by EIA's region code. Two BAs have no code in PUDL and are assigned by hand:
  SIKE (Sikeston Board of Municipal Utilities, Missouri, MISO footprint, reports from 2025) -> MIDW
  WAUE (WAPA Upper Great Plains East, joined SPP in Oct 2015, no data in 2019-2025)         -> CENT
  GRID (Gridforce Energy Management, generation-only, Pacific Northwest)                    -> NW
Alaska and Hawaii are not in EIA-930 and are not covered."""
import os
import pandas as pd

D = os.path.expanduser("~/data")

# code: (name, short description, IANA tz used for local days, stations[(id, label)])
REGIONS = {
    "CAL":  ("California", "CAISO, LADWP, BANC, IID, TIDC", "America/Los_Angeles",
             [("USW00023174", "Los Angeles"), ("USW00023234", "San Francisco"), ("USW00023232", "Sacramento"), ("USW00093193", "Fresno")]),
    "CAR":  ("Carolinas", "Duke Energy, Santee Cooper, Dominion SC", "America/New_York",
             [("USW00013881", "Charlotte"), ("USW00013722", "Raleigh"), ("USW00013883", "Columbia SC")]),
    "CENT": ("Central", "Southwest Power Pool (SPP)", "America/Chicago",
             [("USW00013967", "Oklahoma City"), ("USW00003947", "Kansas City"), ("USW00014942", "Omaha"), ("USW00003928", "Wichita")]),
    "FLA":  ("Florida", "FPL, Duke Florida, TECO, JEA and others", "America/New_York",
             [("USW00012839", "Miami"), ("USW00012842", "Tampa"), ("USW00012815", "Orlando"), ("USW00013889", "Jacksonville")]),
    "MIDA": ("Mid-Atlantic", "PJM Interconnection", "America/New_York",
             [("USW00013739", "Philadelphia"), ("USW00093738", "Washington Dulles"), ("USW00094846", "Chicago"), ("USW00094823", "Pittsburgh"), ("USW00014821", "Columbus")]),
    "MIDW": ("Midwest", "MISO, LG&E-KU, AECI", "America/Chicago",
             [("USW00014922", "Minneapolis"), ("USW00094847", "Detroit"), ("USW00013994", "St. Louis"), ("USW00093819", "Indianapolis"), ("USW00012916", "New Orleans")]),
    "NE":   ("New England", "ISO New England", "America/New_York",
             [("USW00014739", "Boston"), ("USW00014740", "Hartford")]),
    "NY":   ("New York", "New York ISO", "America/New_York",
             [("USW00094728", "New York City"), ("USW00014732", "LaGuardia"), ("USW00014735", "Albany"), ("USW00014733", "Buffalo")]),
    "NW":   ("Northwest", "BPA, PacifiCorp, NV Energy, Xcel Colorado and others", "America/Los_Angeles",
             [("USW00024233", "Seattle"), ("USW00024229", "Portland"), ("USW00024127", "Salt Lake City"), ("USW00003017", "Denver"), ("USW00024131", "Boise")]),
    "SE":   ("Southeast", "Southern Company, PowerSouth", "America/Chicago",
             [("USW00013874", "Atlanta"), ("USW00013876", "Birmingham")]),
    "SW":   ("Southwest", "APS, SRP, TEP, PNM, El Paso Electric", "America/Phoenix",
             [("USW00023183", "Phoenix"), ("USW00023160", "Tucson"), ("USW00023050", "Albuquerque"), ("USW00023044", "El Paso")]),
    "TEN":  ("Tennessee", "Tennessee Valley Authority", "America/Chicago",
             [("USW00013897", "Nashville"), ("USW00013893", "Memphis"), ("USW00013891", "Knoxville")]),
    "TEX":  ("Texas", "ERCOT", "America/Chicago",
             [("USW00012960", "Houston"), ("USW00003927", "Dallas-Fort Worth"), ("USW00012921", "San Antonio"), ("USW00013904", "Austin")]),
}
US48 = "US48"
MANUAL = {"SIKE": "MIDW", "WAUE": "CENT", "GRID": "NW"}


def ba_region():
    b = pd.read_parquet(f"{D}/core_eia__codes_balancing_authorities.parquet")
    m = dict(zip(b.code, b.balancing_authority_region_code_eia))
    m.update(MANUAL)
    return {k: v for k, v in m.items() if isinstance(v, str)}


def station_coords():
    out = {}
    ids = {s for r in REGIONS.values() for s, _ in r[3]}
    with open(f"{D}/ghcnd-stations.txt") as f:
        for line in f:
            sid = line[:11]
            if sid in ids:
                out[sid] = (float(line[12:20]), float(line[21:30]))
    assert len(out) == len(ids), ids - set(out)
    return out
