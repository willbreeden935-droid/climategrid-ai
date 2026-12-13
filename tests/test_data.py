"""Integrity of the optimizer inputs shipped with the website (site/regions/<REGION>.json)."""
import json
import os

import numpy as np
import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
IDX = json.load(open(os.path.join(ROOT, 'site', 'regions', 'index.json')))['regions']
CODES = [r['region'] for r in IDX]
_cache = {}


def O(code):
    if code not in _cache:
        _cache[code] = json.load(open(os.path.join(ROOT, 'site', 'regions', f'{code}.json')))
    return _cache[code]


def test_all_regions_present():
    assert set(CODES) == {'CAL', 'CAR', 'CENT', 'FLA', 'MIDA', 'MIDW', 'NE', 'NY', 'NW', 'SE', 'SW', 'TEN', 'TEX', 'US48'}


@pytest.mark.parametrize('code', CODES)
def test_series_complete(code):
    o = O(code)
    for y in o['years']:
        s = o['series'][str(y)]
        assert len(s['load']) == len(s['solar']) == len(s['wind']) == len(s['hydro']) == len(s['other']) == 365 * 8
        assert len(s['sa']) == len(s['sb']) == len(s['month']) == 365
        assert min(s['load']) > 0.2 * max(s['load'])           # no dropouts left after cleaning (ISO-NE's spring minimum is ~24% of peak)
        assert 0 <= min(s['solar']) and max(s['solar']) <= 1000
        assert 0 <= min(s['wind']) and max(s['wind']) <= 1000
        assert min(s['hydro']) >= 0 and min(s['other']) >= 0


@pytest.mark.parametrize('code', CODES)
def test_capacity_factors_plausible(code):
    o = O(code)
    for y in o['years']:
        s = o['series'][str(y)]
        assert 0.12 < np.mean(s['solar']) / 1000 < 0.36
        assert 0.15 < np.mean(s['wind']) / 1000 < 0.50


@pytest.mark.parametrize('code', CODES)
def test_rep_days_cover_year(code):
    for y in O(code)['years']:
        R = O(code)['rep_days'][str(y)]
        assert sum(r['weight'] for r in R) == 365
        assert len({r['day'] for r in R}) == len(R)
        assert any(r['kind'] == 'highest demand' for r in R)


@pytest.mark.parametrize('code', CODES)
def test_climate_sensitivity_positive_in_summer(code):
    s = O(code)['series']['2023']
    m = np.array(s['month'])
    a = np.array(s['sa'])
    assert a[(m >= 6) & (m <= 8)].mean() > 0
    assert a[(m == 1)].mean() < a[(m == 7)].mean()


def test_costs_present():
    c0 = O('TEX')['cost']
    for sc in ['Conservative', 'Moderate', 'Advanced']:
        c = c0[sc]
        for k in ['solar', 'wind', 'CCGT', 'OCGT', 'nuclear', 'bat_P']:
            assert c[k]['capex_kw']['2030'] > 0
        assert c['bat_E']['capex_kwh']['2030'] > 0
    assert c0['Advanced']['solar']['capex_kw']['2040'] < c0['Conservative']['solar']['capex_kw']['2040']
    assert all(O(k)['cost'] == c0 for k in CODES)       # national ATB costs everywhere


@pytest.mark.parametrize('code', CODES)
def test_fleet_years(code):
    f = O(code)['fleet']
    assert set(str(y) for y in range(2026, 2061)) <= set(f)
    assert f['2050']['coal'] <= f['2026']['coal']
    assert f['2026']['CCGT'] + f['2026']['OCGT'] + f['2026']['nuclear'] + f['2026']['hydro'] > 0


def test_regions_sum_to_lower48():
    tot = sum(sum(O(c)['series']['2025']['load']) for c in CODES if c != 'US48')
    assert abs(tot / sum(O('US48')['series']['2025']['load']) - 1) < 0.01
    cap = sum(O(c)['fleet']['2026']['nuclear'] for c in CODES if c != 'US48')
    assert cap <= O('US48')['fleet']['2026']['nuclear'] + 1


def test_uri_flagged_only_where_estimated():
    assert O('TEX')['uri']['estimated_peak_mw'] > O('TEX')['uri']['observed_peak_mw']
    assert O('CAL')['uri'] is None
