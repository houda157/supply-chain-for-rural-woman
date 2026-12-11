import pytest

from projetro.common.gurobi_utils import gurobi_available
from projetro.common.validation import ValidationError
from projetro.m1.demo import make_demo_inputs
from projetro.m1.model import solve_m1

pytestmark = pytest.mark.skipif(not gurobi_available(), reason="gurobipy unavailable")


def test_demo_solves_expected_variant():
    inp = make_demo_inputs()
    rep = solve_m1(inp, quiet=True)
    assert rep["status_name"] == "OPTIMAL"
    sol = rep["solution"]
    assert len(sol["hubs_open"]) == 1
    assert sol["hubs_open"][0]["hub_id"] == "H1"
    assert abs(rep["obj"] - sol["expected_total_tnd"]) <= 1e-5 * max(1.0, abs(rep["obj"]))
    assert len(sol["block_assignment"]) == len(inp.scenarios) * len(inp.blocks)
    assert rep["kpis"]["supply_coverage"] > 0.99
    assert rep["kpis"]["demand_coverage"] > 0.99


def test_demo_worst_and_cvar_solve():
    inp = make_demo_inputs()
    for variant in ("worst", "cvar"):
        rep = solve_m1(inp, variant=variant, quiet=True)
        assert rep["status_name"] == "OPTIMAL", variant
        assert rep["solution"] is not None


def test_validate_rejects_bad_probabilities():
    inp = make_demo_inputs()
    inp.prob = {"S0": 0.5, "S1": 0.6}
    with pytest.raises(ValidationError):
        inp.validate()
