from __future__ import annotations

import pytest

from projetro.common.validation import ValidationError
from projetro.m2.demo import make_demo_inputs
from projetro.m2.inputs import eligible_allocations
from projetro.m2.model import objective_from_solution, solve_m2
from projetro.m2.pipeline import run_m2


def test_demo_optimal_full_service_and_cost():
    inp = make_demo_inputs()
    r = solve_m2(inp)
    assert r["status_name"] == "OPTIMAL"
    assert r["solution"] is not None
    assert r["cost_tnd"] == pytest.approx(240.0, abs=1e-6)
    orders = {o["order_id"]: o for o in r["solution"]["order_summary"]}
    assert orders["O1"]["served_kg"] == pytest.approx(150.0)
    assert orders["O2"]["served_kg"] == pytest.approx(100.0)
    assert orders["O1"]["unserved_kg"] == 0.0
    assert orders["O2"]["unserved_kg"] == 0.0
    fa = {f["product_id"]: f["alpha_eq"] for f in r["solution"]["fairness_rates"]}
    assert fa["FIG"] > 0 and fa["OLIVE"] > 0
    math = objective_from_solution(inp, r["solution"])
    assert math["total_cost_tnd"] == pytest.approx(r["stage1_obj"], rel=1e-5)


def test_offers_and_max_share_respected():
    inp = make_demo_inputs()
    r = solve_m2(inp)
    allocs = r["solution"]["allocations"]
    by_offer: dict[tuple[str, str, str], float] = {}
    for a in allocs:
        k = (a["producer_id"], a["product_id"], a["week_id"])
        by_offer[k] = by_offer.get(k, 0.0) + a["allocated_kg"]
    for k, kg in by_offer.items():
        assert kg <= inp.offers[k] + 1e-6
    for c, o in inp.orders.items():
        by_prod: dict[str, float] = {}
        for a in allocs:
            if a["order_id"] == c:
                by_prod[a["producer_id"]] = by_prod.get(a["producer_id"], 0.0) + a["allocated_kg"]
        for i, kg in by_prod.items():
            assert kg <= inp.params["s_max"] * o["quantity_kg"] + 1e-6


def test_grade_eligibility_filters_producer():
    inp = make_demo_inputs()
    inp.orders["O1"]["min_grade"] = "A"  # PR2 is grade B for FIG
    elig = eligible_allocations(inp)
    assert not any(i == "PR2" and c == "O1" for (i, c, _t) in elig)
    r = solve_m2(inp)
    assert all(a["producer_id"] != "PR2" for a in r["solution"]["allocations"]
               if a["order_id"] == "O1")


def test_missing_alloc_cost_raises():
    inp = make_demo_inputs()
    del inp.alloc_cost[("PR1", "FIG", "2026-W01")]
    with pytest.raises(ValidationError):
        solve_m2(inp)


def test_weighted_mode_matches_objective():
    inp = make_demo_inputs()
    r = solve_m2(inp, mode="weighted")
    assert r["status_name"] == "OPTIMAL"
    math = objective_from_solution(inp, r["solution"])
    assert math["weighted_objective_tnd"] == pytest.approx(r["obj"], abs=1e-4)


def test_pipeline_writes_outputs(tmp_path):
    inp = make_demo_inputs()
    r = run_m2(inp, run_dir=tmp_path)
    assert r["solution"] is not None
    for name in ("allocations", "order_summary", "fairness_rates",
                 "producer_revenue", "to_m4"):
        assert (tmp_path / f"{name}.csv").exists(), name
    assert (tmp_path / "m2_report.json").exists()
