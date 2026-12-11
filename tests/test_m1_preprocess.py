import math

import pytest

from projetro.m1 import preprocess as pp


def test_e1_gates_on_forest_distance():
    out = pp.e1_eligible_women({"B1": 100.0, "B2": 50.0},
                               {"B1": 3.0, "B2": 20.0},
                               eps0=0.2, d_forest_max_km=10.0)
    assert out["B1"]["M_pot"] == pytest.approx(20.0)
    assert out["B2"]["M_pot"] == 0.0
    with pytest.raises(ValueError):
        pp.e1_eligible_women({"B1": 1.0}, {}, eps0=0.5)


def test_e2_capacity_prior_and_mean():
    assert pp.e2_picker_capacity(10.0, 44.0) == pytest.approx(440.0)
    assert pp.e2_block_cap([]) == pytest.approx(440.0)
    assert pp.e2_block_cap([400.0, 600.0]) == pytest.approx(500.0)


def test_e12_collection_cost_per_kg():
    tau = pp.e12_collection_cost_per_kg(100.0, 2.0, 50.0, 50.0, 10.0, 1.0, 1.0, 500.0, 0.8)
    assert tau == pytest.approx(170.0 / 400.0)


def test_e13_walk_speed():
    assert pp.e13_walk_speed(0.0) == pytest.approx(6.0 * math.exp(-3.5 * 0.05))


def test_e15_postal_tariff_bands():
    assert pp.e15_tariff(1.5) == pytest.approx(4.300)
    assert pp.e15_tariff(2.0) == pytest.approx(4.300)
    assert pp.e15_tariff(2.1) == pytest.approx(4.600)
    assert pp.e15_tariff(3.0) == pytest.approx(4.600)
    with pytest.raises(ValueError):
        pp.e15_tariff(31.0)


def test_e15_eligibility():
    assert pp.e15_eligible(10.0, True, d_max_post_km=30.0)
    assert not pp.e15_eligible(10.0, False)
    assert not pp.e15_eligible(40.0, True, d_max_post_km=30.0)


def test_e18_crf_limits():
    assert pp.e18_crf(0.0, 10) == pytest.approx(0.1)
    assert pp.e18_crf(0.05, 10) == pytest.approx(0.12950, abs=1e-4)


def test_e18_annualized():
    assert pp.e18_annualized(1000.0, 0.1, 50.0) == pytest.approx(150.0)


def test_e19_keeps_knn_cheapest_feasible():
    tau = {("B1", "H1"): 0.10, ("B1", "H2"): 0.05, ("B1", "H3"): 0.20}
    length = {k: 10.0 for k in tau}
    time = {k: 1.0 for k in tau}
    arcs = pp.e19_feasible_arcs(
        tau, length, time, L_max_km=50.0, T_max_fresh_h=None, fresh=False,
        hub_available={"H1": True, "H2": True, "H3": True},
        road_available={k: True for k in tau}, knn=2)
    assert arcs["B1"] == ["H2", "H1"]
