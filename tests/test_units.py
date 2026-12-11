import pytest

from projetro.common import units as u


def test_km_metre_roundtrip():
    assert u.m_to_km(u.km_to_m(12.5)) == pytest.approx(12.5)


def test_time_conversions():
    assert u.min_to_h(90) == pytest.approx(1.5)
    assert u.h_to_s(1) == pytest.approx(3600)


def test_slope_percent_not_degrees():
    assert u.percent_to_gradient(10) == pytest.approx(0.10)
    assert u.gradient_to_percent(0.10) == pytest.approx(10)


def test_litres_requires_valid_density():
    assert u.litres_to_kg(2, 0.9) == pytest.approx(1.8)
    with pytest.raises(ValueError):
        u.litres_to_kg(2, 0)
    with pytest.raises(ValueError):
        u.litres_to_kg(2, -1)


def test_road_cost_convention():
    assert u.road_leg_cost_per_kg(0.05, 40) == pytest.approx(2.0)
    assert u.road_leg_cost_total(0.05, 40, 100) == pytest.approx(200.0)
