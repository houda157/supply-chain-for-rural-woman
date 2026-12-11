import pandas as pd
import pytest

from projetro.common.gurobi_utils import gurobi_available
from projetro.m1.demo import make_demo_inputs
from projetro.m1.model import objective_from_solution
from projetro.m1.pipeline import run_m1

pytestmark = pytest.mark.skipif(not gurobi_available(), reason="gurobipy unavailable")


def test_math_objective_matches_solver_and_outputs(tmp_path):
    inp = make_demo_inputs()
    reg = pd.DataFrame({"producer_id": ["P1", "P2"], "block_id": ["B1", "B2"]})
    rep = run_m1(inp, run_dir=tmp_path, producer_registry=reg, quiet=True)
    assert rep["status_name"] == "OPTIMAL"
    math = rep["solution"]["math_check"]
    assert math["expected_total_tnd"] == pytest.approx(rep["obj"], rel=1e-9)

    for name in ("hubs_open", "hub_capacities", "block_assignment", "zone_assignment",
                 "post_assignment", "flows", "cost_components", "supply_forecast",
                 "demand_forecast", "transport_estimates", "producer_attachment"):
        assert (tmp_path / f"{name}.csv").exists(), name

    pa = pd.read_csv(tmp_path / "producer_attachment.csv")
    assert set(pa["hub_id"].dropna()) == {"H1"}
    comps = pd.read_csv(tmp_path / "cost_components.csv")
    assert abs(comps["R_s"].sum()) >= 0.0


def test_objective_from_solution_is_term_by_term():
    inp = make_demo_inputs()
    from projetro.m1.model import build_m1_model
    m, vd = build_m1_model(inp)
    m.optimize()
    from projetro.m1.model import extract_solution
    sol = extract_solution(inp, vd)
    math = objective_from_solution(inp, sol)
    assert math["expected_total_tnd"] == pytest.approx(m.ObjVal, rel=1e-9)
    assert set(math["components"]) == set(inp.scenarios)
