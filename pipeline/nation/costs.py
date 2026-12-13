"""New-build costs from NREL ATB 2024 v3 (Market case, 30-year cost recovery), Conservative / Moderate / Advanced, in 2024 dollars
(ATB 2022$ x CPI-U 313.689/292.655). Utility PV Class 5, land-based wind Class 4, NG 2-on-1 CC (H-frame), NG CT (F-frame),
large nuclear; batteries split into power ($/kW) and energy ($/kWh) by a linear fit across the 2-10 hour ATB systems.
National costs (ATB has no regional multipliers in this table)."""
import os

import numpy as np
import pandas as pd

D = os.path.expanduser("~/data")
CPI_2022_TO_2024 = 313.689 / 292.655


def atb_costs():
    a = pd.read_csv(f'{D}/ATBe_2024.csv', low_memory=False)
    a = a[(a.core_metric_case == 'Market') & (a.crpyears == 30)]
    def atb(tech, detail, param, scen):
        x = a[(a.technology == tech) & (a.techdetail == detail) & (a.core_metric_parameter == param) & (a.scenario == scen)]
        x = x.groupby('core_metric_variable').value.first()
        return {int(k): float(v)*(CPI_2022_TO_2024 if param in ('CAPEX', 'Fixed O&M', 'Variable O&M') else 1.0) for k, v in x.items() if 2025 <= int(k) <= 2050}
    cost = {}
    for scen in ['Conservative', 'Moderate', 'Advanced']:
        c = {}
        for key, tech, det in [('solar', 'UtilityPV', 'Class5'), ('wind', 'LandbasedWind', 'Class4'),
                               ('CCGT', 'NaturalGas_FE', 'NG 2-on-1 Combined Cycle (H-Frame)'), ('OCGT', 'NaturalGas_FE', 'NG Combustion Turbine (F-Frame)'),
                               ('nuclear', 'Nuclear', 'Nuclear - Large')]:
            c[key] = {'capex_kw': atb(tech, det, 'CAPEX', scen), 'fom_kw_yr': atb(tech, det, 'Fixed O&M', scen)}
            if key in ('CCGT', 'OCGT', 'nuclear'):
                c[key]['vom_mwh'] = atb(tech, det, 'Variable O&M', scen); c[key]['heat_rate'] = atb(tech, det, 'Heat Rate', scen)
        c['nuclear']['fuel_mwh'] = atb('Nuclear', 'Nuclear - Large', 'Fuel', scen)
        # battery: ATB gives $/kW for 2,4,6,8,10-hour systems; split into power ($/kW) and energy ($/kWh) by a linear fit
        caps = {hrs: atb('Utility-Scale Battery Storage', f'{hrs}Hr Battery Storage', 'CAPEX', scen) for hrs in [2, 4, 6, 8, 10]}
        foms = {hrs: atb('Utility-Scale Battery Storage', f'{hrs}Hr Battery Storage', 'Fixed O&M', scen) for hrs in [2, 4, 6, 8, 10]}
        P = {}; E = {}; Pf = {}; Ef = {}
        for yr in caps[4]:
            hrs = np.array([2, 4, 6, 8, 10]); v = np.array([caps[hh][yr] for hh in hrs]); fv = np.array([foms[hh][yr] for hh in hrs])
            e, p = np.polyfit(hrs, v, 1); ef, pf = np.polyfit(hrs, fv, 1)
            P[yr], E[yr], Pf[yr], Ef[yr] = p, e, pf, ef
        c['bat_P'] = {'capex_kw': P, 'fom_kw_yr': Pf}; c['bat_E'] = {'capex_kwh': E, 'fom_kwh_yr': Ef}
        cost[scen] = c
    return rnd(cost)


def rnd(o, nd=3):
    if isinstance(o, dict):
        return {str(k): rnd(v, nd) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [rnd(v, nd) for v in o]
    if isinstance(o, (float, np.floating)):
        return round(float(o), nd)
    if isinstance(o, np.integer):
        return int(o)
    return o
