import pytest

from projetro.common import gurobi_utils as g

pytestmark = pytest.mark.skipif(
    not g.gurobi_available(), reason="gurobipy not available")


def test_tiny_lp_solves():
    gp = g.gp
    m = gp.Model()
    m.Params.OutputFlag = 0
    x = m.addVar(lb=0, name="x")
    m.addConstr(x <= 3, name="cap")
    m.setObjective(x, g.GRB.MAXIMIZE)
    report = g.solve_and_report(m)
    assert report["sol_count"] == 1
    assert report["obj"] == pytest.approx(3.0)
    assert report["status_name"] == "OPTIMAL"
    m.dispose()


def test_size_guard():
    g.guard_model_size(10, 10, restricted=True)
    with pytest.raises(g.LicenseCapacityError):
        g.guard_model_size(5000, 5000, restricted=True)
    g.guard_model_size(5000, 5000, restricted=False)
