"""Integrity of the optimizer inputs shipped with the website (site/opt.json)."""
import json, os
import numpy as np
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
O = json.load(open(os.path.join(ROOT, 'site', 'opt.json')))


def test_series_complete():
    for y in O['years']:
        s = O['series'][str(y)]
        assert len(s['load']) == len(s['solar']) == len(s['wind']) == 365 * 8
        assert len(s['sa']) == len(s['sb']) == len(s['month']) == 365
        assert min(s['load']) > 15000 and max(s['load']) < 120000      # ERCOT MW range
        assert 0 <= min(s['solar']) and max(s['solar']) <= 1000
        assert 0 <= min(s['wind']) and max(s['wind']) <= 1000


def test_rep_days_cover_year():
    for y in O['years']:
        R = O['rep_days'][str(y)]
        assert sum(r['weight'] for r in R) == 365
        assert len({r['day'] for r in R}) == len(R)
        assert any(r['kind'] == 'highest demand' for r in R)


def test_climate_sensitivity_positive_in_summer():
    s = O['series']['2023']; m = np.array(s['month']); a = np.array(s['sa'])
    assert a[(m >= 6) & (m <= 8)].mean() > 0          # warming raises summer demand
    assert a[(m == 1)].mean() < a[(m == 7)].mean()


def test_costs_present():
    for sc in ['Conservative', 'Moderate', 'Advanced']:
        c = O['cost'][sc]
        for k in ['solar', 'wind', 'CCGT', 'OCGT', 'nuclear', 'bat_P']:
            assert c[k]['capex_kw']['2030'] > 0
        assert c['bat_E']['capex_kwh']['2030'] > 0
    assert O['cost']['Advanced']['solar']['capex_kw']['2040'] < O['cost']['Conservative']['solar']['capex_kw']['2040']


def test_fleet_years():
    assert set(str(y) for y in range(2026, 2061)) <= set(O['fleet'])
    assert O['fleet']['2050']['coal'] <= O['fleet']['2026']['coal']


def test_uri_flagged():
    assert O['uri']['estimated_peak_mw'] > O['uri']['observed_peak_mw']
