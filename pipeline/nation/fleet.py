"""Existing fleet, heat rates and fuel prices per region (EIA-860/923 via PUDL out_eia__yearly_generators).
Fleet in a target year = generators 'existing' in the latest EIA-860, minus announced retirements, minus fossil units older than
60 years (assumption). Oil combustion turbines / engines are counted with gas peakers and oil steam units with gas steam (assumption:
same dispatch role; their fuel is priced as gas). Pumped-storage hydro is counted as storage with 10 hours of energy (assumption;
EIA-860 does not report its energy capacity). Conventional hydro is dispatched within each day's observed hydro energy."""
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(__file__))
from regions import D, REGIONS, US48, ba_region  # noqa: E402

PS_HOURS = 10.0
_G = None


def _gens():
    global _G
    if _G is None:
        g = pd.read_parquet(f"{D}/gens.parquet", columns=["balancing_authority_code_eia", "report_date", "fuel_type_code_pudl", "prime_mover_code",
                                                          "technology_description", "capacity_mw", "operational_status", "planned_generator_retirement_date",
                                                          "energy_storage_capacity_mwh", "generator_operating_date", "unit_heat_rate_mmbtu_per_mwh",
                                                          "fuel_cost_per_mmbtu", "total_mmbtu", "net_generation_mwh"])
        g["report_date"] = pd.to_datetime(g.report_date)
        g["region"] = g.balancing_authority_code_eia.map(ba_region())
        _G = g
    return _G


def _sel(g, region):
    return g if region == US48 else g[g.region == region]


def existing_fleet(region, target_year):
    g = _gens()
    e = _sel(g[(g.report_date == g.report_date.max()) & (g.operational_status == "existing")], region).copy()
    pr = pd.to_datetime(e.planned_generator_retirement_date)
    age = target_year - pd.to_datetime(e.generator_operating_date).dt.year
    alive = (pr.isna() | (pr.dt.year > target_year)) & ~((age > 60) & e.fuel_type_code_pudl.isin(["coal", "gas", "oil"]))
    e = e[alive]
    F = {}
    F["coal"] = e[e.fuel_type_code_pudl == "coal"].capacity_mw.sum()
    gas = e[e.fuel_type_code_pudl.isin(["gas", "oil"])]
    F["CCGT"] = gas[gas.prime_mover_code.isin(["CA", "CT", "CS"])].capacity_mw.sum()
    F["OCGT"] = gas[gas.prime_mover_code.isin(["GT", "IC"])].capacity_mw.sum()
    F["gas_steam"] = gas[~gas.prime_mover_code.isin(["CA", "CT", "CS", "GT", "IC"])].capacity_mw.sum()
    F["nuclear"] = e[e.fuel_type_code_pudl == "nuclear"].capacity_mw.sum()
    F["solar"] = e[e.fuel_type_code_pudl == "solar"].capacity_mw.sum()
    F["wind"] = e[e.fuel_type_code_pudl == "wind"].capacity_mw.sum()
    ps = e[e.technology_description.str.contains("Pumped", na=False)]
    hy = e[(e.fuel_type_code_pudl == "hydro") & ~e.technology_description.str.contains("Pumped", na=False)]
    F["hydro"] = hy.capacity_mw.sum()
    b = e[e.technology_description.str.contains("Batter", na=False)]
    F["bat_P"] = b.capacity_mw.sum() + ps.capacity_mw.sum()
    F["bat_E"] = b.energy_storage_capacity_mwh.fillna(b.capacity_mw * 4).sum() + PS_HOURS * ps.capacity_mw.sum()
    F["pumped_hydro_mw"] = ps.capacity_mw.sum()
    F["oil_mw"] = e[e.fuel_type_code_pudl == "oil"].capacity_mw.sum()
    return {k: float(v) for k, v in F.items()}


def heat_rates_and_prices(region, year=2024):
    """Generation-weighted unit heat rates and fuel-weighted delivered fuel cost (EIA-923) for the region's fleet in `year`."""
    g = _gens()
    x = _sel(g[g.report_date.dt.year == year], region)
    x = x[(x.net_generation_mwh > 0) & x.unit_heat_rate_mmbtu_per_mwh.between(5, 25)]

    def hr(m):
        y = x[m]
        return float(np.average(y.unit_heat_rate_mmbtu_per_mwh, weights=y.net_generation_mwh)) if len(y) else None

    def price(fuel):
        y = x[(x.fuel_type_code_pudl == fuel) & x.fuel_cost_per_mmbtu.between(0.5, 30) & (x.total_mmbtu > 0)]
        return float(np.average(y.fuel_cost_per_mmbtu, weights=y.total_mmbtu)) if len(y) else None
    gas = x.fuel_type_code_pudl == "gas"
    return {"CCGT": hr(gas & x.prime_mover_code.isin(["CA", "CT", "CS"])), "gas_steam": hr(gas & (x.prime_mover_code == "ST")),
            "OCGT_reported": hr(gas & x.prime_mover_code.isin(["GT", "IC"])), "coal": hr(x.fuel_type_code_pudl == "coal"),
            "gas_price": price("gas"), "coal_price": price("coal")}


if __name__ == "__main__":
    rows = []
    for r in list(REGIONS) + [US48]:
        f = existing_fleet(r, 2026)
        h = heat_rates_and_prices(r)
        rows.append({"region": r, **{k: round(v / 1e3, 1) for k, v in f.items()}, **{k: (round(v, 2) if v else None) for k, v in h.items()}})
    pd.set_option("display.width", 300)
    print(pd.DataFrame(rows).to_string())
