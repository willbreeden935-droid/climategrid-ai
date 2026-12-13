"""Behavioural checks of the optimizer (Python reference model)."""
import pytest
from opt_core import load_data, solve
D = load_data()


@pytest.fixture(scope='module')
def base():
    return solve(D, dict(target_year=2040))


def test_solves(base):
    assert base['status'] == 'optimal' and base['unserved_gwh'] < 0.5


def test_carbon_price_cuts_emissions(base):
    hi = solve(D, dict(target_year=2040, carbon_price=190, carbon_basis='lifecycle'))
    gas = lambda r: r['gen_twh']['ccO'] + r['gen_twh']['ccN'] + r['gen_twh']['gtO'] + r['gen_twh']['gtN'] + r['gen_twh']['co']
    assert gas(hi) < gas(base)


def test_more_demand_costs_more(base):
    assert solve(D, dict(target_year=2040, growth=0.03))['objective_busd'] > base['objective_busd']


def test_outages_cause_shortfall():
    p = dict(target_year=2026, weather_year=2021, mode='dispatch', days=[36, 52], fixed_build={}, use_reserve=False)
    a = solve(D, p); b = solve(D, dict(p, thermal_outage=0.3))
    assert b['unserved_gwh'] > a['unserved_gwh'] + 50


def test_flexibility_does_not_raise_cost(base):
    no = solve(D, dict(target_year=2040, allow=dict(vpp=False, ee=False)))
    assert no['objective_busd'] >= base['objective_busd'] - 1e-6


def test_rep_days_close_to_full_year(base):
    full = solve(D, dict(target_year=2040, mode='full'))
    assert abs(base['objective_busd'] / full['objective_busd'] - 1) < 0.08
