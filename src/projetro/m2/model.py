"""M2 grouped-order allocation LP (maths reference section 4).

Continuous LP: allocations ``g[i,c,t]``, unserved ``u[c]`` and per-product
fairness ``alpha[p]``. Gurobi is the only solver. Fairness is solved
lexicographically by default (cost first, then max-min), with the weighted
``lambda_eq`` variant available.
"""

from __future__ import annotations

from dataclasses import dataclass

import gurobipy as gp
from gurobipy import GRB

from projetro.common.gurobi_utils import configure_model, solve_and_report
from projetro.common.validation import ValidationError, check_objective_tolerance
from projetro.m2.inputs import M2Inputs, eligible_allocations, fairness_offers

# LP feasibility tolerances leave sub-gram allocations; allow a slightly wider
# relative objective check than the MIP default (still tight, 1e-5).
OBJ_TOL = 1e-5


@dataclass
class _Expr:
    cost: object
    penalty: object
    procurement: object


def build_m2_model(inp: M2Inputs, *, fairness: bool = False):
    prm = inp._params()
    rank = inp.grade_rank()
    elig = eligible_allocations(inp)
    s_max = float(prm["s_max"])
    chi_buy = bool(prm["chi_buy"])
    pen_default = float(prm["unserved_penalty_tnd_per_kg"])

    missing = sorted({(i, inp.orders[c]["product_id"], t) for (i, c, t) in elig
                      if (i, inp.orders[c]["product_id"], t) not in inp.alloc_cost})
    if missing:
        raise ValidationError(
            f"M2: missing alloc_cost for {len(missing)} eligible offer(s), "
            f"e.g. {missing[:5]}")

    m = gp.Model("M2")
    g = m.addVars(elig, lb=0.0, name="g") if elig else {}
    u = m.addVars(list(inp.orders), lb=0.0, name="u")

    # M2-1 order balance
    for c, o in inp.orders.items():
        m.addConstr(
            gp.quicksum(g[i, c2, t] for (i, c2, t) in elig if c2 == c) + u[c]
            == float(o["quantity_kg"]), name=f"balance[{c}]")

    # M2-2 shared offer capacity
    offer_keys = sorted({(i, p, t) for (i, c, t) in elig
                         for p in [inp.orders[c]["product_id"]]
                         if inp.offers.get((i, p, t), 0.0) > 0})
    for (i, p, t) in offer_keys:
        terms = [g[ii, c, tt] for (ii, c, tt) in elig
                 if ii == i and tt == t and inp.orders[c]["product_id"] == p]
        if terms:
            m.addConstr(gp.quicksum(terms) <= float(inp.offers[(i, p, t)]),
                        name=f"offer[{i},{p},{t}]")

    # M2-3 maximum producer share in an order (grouped orders only, maths §4:
    # individual orders carry apply_share_cap=False and are exempt)
    for c, o in inp.orders.items():
        if not o.get("apply_share_cap", True):
            continue
        for i in {ii for (ii, cc, _t) in elig if cc == c}:
            terms = [g[i, c, t] for (ii, cc, t) in elig if ii == i and cc == c]
            m.addConstr(gp.quicksum(terms) <= s_max * float(o["quantity_kg"]),
                        name=f"share[{i},{c}]")

    # M2-4 sustainable quota (shared ledger with optional M3 reserve)
    qkeys = sorted({(inp.producer_zone.get(i, "?"), inp.orders[c]["product_id"], t)
                    for (i, c, t) in elig} | set(inp.reserve_m3))
    for (z, p, t) in qkeys:
        terms = [g[i, c, tt] for (i, c, tt) in elig
                 if inp.producer_zone.get(i) == z
                 and inp.orders[c]["product_id"] == p and tt == t]
        reserve = float(inp.reserve_m3.get((z, p, t), 0.0))
        if not terms and reserve <= 0:
            continue
        cap = float(inp.quota.get((z, p, t), 0.0))
        m.addConstr(gp.quicksum(terms) + reserve <= cap,
                    name=f"quota[{z},{p},{t}]")

    e_p, o_elig, _weeks = fairness_offers(inp, elig)
    alpha = {}
    if fairness:
        fair_products = sorted(p for p, producers in e_p.items() if producers)
        alpha_ub = float(prm.get("alpha_max", 1.0))
        alpha = m.addVars(fair_products, lb=0.0, ub=alpha_ub, name="alpha")
        for p in fair_products:
            for i in sorted(e_p[p]):
                terms = [g[ii, c, t] for (ii, c, t) in elig
                         if ii == i and inp.orders[c]["product_id"] == p]
                m.addConstr(gp.quicksum(terms) >= alpha[p] * o_elig[(i, p)],
                            name=f"fair[{p},{i}]")

    procurement = gp.quicksum(
        float(inp.orders[c].get("order_price_tnd_per_kg", 0.0)) * g[i, c, t]
        for (i, c, t) in elig) if chi_buy else 0.0
    collection = gp.quicksum(float(inp.alloc_cost[(i, inp.orders[c]["product_id"], t)])
                             * g[i, c, t] for (i, c, t) in elig)
    penalty = gp.quicksum(
        float(inp.orders[c].get("penalty_tnd_per_kg", pen_default)) * u[c]
        for c in inp.orders)
    cost = collection + procurement + penalty

    vd = {"g": g, "u": u, "alpha": alpha, "elig": elig, "e_p": e_p,
          "o_elig": o_elig}
    return m, vd, _Expr(cost=cost, penalty=penalty, procurement=procurement)


def extract_solution(inp: M2Inputs, vd: dict) -> dict:
    g, u, alpha = vd["g"], vd["u"], vd.get("alpha", {})
    elig = vd["elig"]
    pen_default = float(inp._params()["unserved_penalty_tnd_per_kg"])
    chi_buy = bool(inp._params()["chi_buy"])

    allocs = []
    for (i, c, t) in elig:
        kg = max(0.0, float(g[i, c, t].X))
        if kg <= 1e-9:
            continue
        o = inp.orders[c]
        p = o["product_id"]
        cost = float(inp.alloc_cost[(i, p, t)])
        price = float(o.get("order_price_tnd_per_kg", 0.0))
        allocs.append({
            "producer_id": i, "order_id": c, "product_id": p, "week_id": t,
            "zone_id": inp.producer_zone.get(i), "allocated_kg": kg,
            "alloc_cost_tnd_per_kg": cost, "order_price_tnd_per_kg": price,
            "collection_cost_tnd": cost * kg,
            "procurement_cost_tnd": (price * kg) if chi_buy else 0.0,
            "producer_revenue_tnd": price * kg,
        })

    orders = []
    for c, o in inp.orders.items():
        served = sum(a["allocated_kg"] for a in allocs if a["order_id"] == c)
        unserved = max(0.0, float(o["quantity_kg"]) - served)
        if unserved < 1e-3:  # sub-gram LP tolerance: report as fully served
            unserved = 0.0
            served = float(o["quantity_kg"])
        pen = float(o.get("penalty_tnd_per_kg", pen_default))
        orders.append({
            "order_id": c, "product_id": o["product_id"], "zone_id": o["zone_id"],
            "quantity_kg": float(o["quantity_kg"]), "served_kg": served,
            "unserved_kg": unserved, "penalty_tnd_per_kg": pen,
            "penalty_tnd": pen * unserved,
        })

    fairness = [{"product_id": p, "alpha_eq": max(0.0, float(alpha[p].X))}
                for p in sorted(alpha)]
    for p in sorted(vd["e_p"]):
        if p not in alpha:
            fairness.append({"product_id": p, "alpha_eq": 0.0})

    revenue: dict[str, float] = {}
    for a in allocs:
        revenue[a["producer_id"]] = revenue.get(a["producer_id"], 0.0) + a["producer_revenue_tnd"]

    to_m4 = [{"producer_id": a["producer_id"], "order_id": a["order_id"],
              "destination_zone_id": inp.orders[a["order_id"]]["zone_id"],
              "product_id": a["product_id"], "allocated_kg": a["allocated_kg"],
              "week_id": a["week_id"],
              "deadline_week_id": inp.orders[a["order_id"]]["deadline_week_id"]}
             for a in allocs]

    return {
        "allocations": allocs,
        "order_summary": orders,
        "fairness_rates": fairness,
        "producer_revenue": [{"producer_id": i, "revenue_tnd": v}
                             for i, v in sorted(revenue.items())],
        "to_m4": to_m4,
        "kpis": {
            "served_kg": sum(o["served_kg"] for o in orders),
            "unserved_kg": sum(o["unserved_kg"] for o in orders),
            "service_rate": (sum(o["served_kg"] for o in orders)
                             / sum(o["quantity_kg"] for o in orders)),
        },
    }


def objective_from_solution(inp: M2Inputs, sol: dict) -> dict:
    prm = inp._params()
    chi_buy = bool(prm["chi_buy"])
    lam = float(prm["lam_eq"])
    collection = sum(float(a["collection_cost_tnd"]) for a in sol["allocations"])
    procurement = sum(float(a["procurement_cost_tnd"]) for a in sol["allocations"]) \
        if chi_buy else 0.0
    penalty = sum(float(o["penalty_tnd"]) for o in sol["order_summary"])
    total_cost = collection + procurement + penalty
    fairness = sum(float(f["alpha_eq"]) for f in sol["fairness_rates"])
    return {
        "collection_tnd": collection,
        "procurement_tnd": procurement,
        "penalty_tnd": penalty,
        "total_cost_tnd": total_cost,
        "fairness_sum": fairness,
        "weighted_objective_tnd": total_cost - lam * fairness,
        "component_sum_check": abs(collection + procurement + penalty - total_cost) < 1e-6,
    }


def solve_m2(inp: M2Inputs, *, mode: str | None = None, cost_tol_rel: float | None = None,
             quiet: bool = True, log_path: str | None = None) -> dict:
    inp.validate()
    prm = inp._params()
    mode = mode or str(prm["mode"])
    tol = float(cost_tol_rel if cost_tol_rel is not None else prm["cost_tol_rel"])
    lam = float(prm["lam_eq"])

    if mode == "weighted":
        m, vd, expr = build_m2_model(inp, fairness=True)
        m.setObjective(expr.cost - lam * gp.quicksum(vd["alpha"].values()), GRB.MINIMIZE)
        configure_model(m, name="M2_weighted", quiet=quiet, log_path=log_path)
        report = solve_and_report(m)
        if report["sol_count"] <= 0:
            report["solution"] = None
            return report
        sol = extract_solution(inp, vd)
        math = objective_from_solution(inp, sol)
        check_objective_tolerance(math["weighted_objective_tnd"], report["obj"], tol=OBJ_TOL)
        report.update({"method": "weighted", "cost_tnd": math["total_cost_tnd"],
                       "solution": sol, "math_check": math, "kpis": sol["kpis"]})
        return report

    # Lexicographic: stage 1 = minimum cost; stage 2 = max-min fairness in the
    # cost-optimal face (within a small tolerance).
    m1, vd1, expr1 = build_m2_model(inp, fairness=False)
    m1.setObjective(expr1.cost, GRB.MINIMIZE)
    configure_model(m1, name="M2_cost", quiet=quiet, log_path=log_path)
    r1 = solve_and_report(m1)
    if r1["sol_count"] <= 0:
        r1["solution"] = None
        return r1
    cost1 = float(r1["obj"])

    m2, vd2, expr2 = build_m2_model(inp, fairness=True)
    m2.addConstr(expr2.cost <= cost1 * (1.0 + tol) + 1e-6, name="cost_cap")
    m2.setObjective(-gp.quicksum(vd2["alpha"].values()), GRB.MINIMIZE)
    configure_model(m2, name="M2_fair", quiet=quiet, log_path=log_path)
    r2 = solve_and_report(m2)

    warnings: list[str] = []
    if r2["sol_count"] <= 0:
        warnings.append("fairness stage infeasible/unbounded; using cost-optimal solution")
        sol = extract_solution(inp, vd1)
        for f in sol["fairness_rates"]:
            f["alpha_eq"] = 0.0
        math = objective_from_solution(inp, sol)
        check_objective_tolerance(math["total_cost_tnd"], cost1, tol=OBJ_TOL)
        report = {**r1, "method": "lexicographic", "stage1_obj": cost1,
                  "stage2_obj": None, "cost_tnd": cost1, "solution": sol,
                  "math_check": math, "kpis": sol["kpis"], "warnings": warnings}
        return report

    sol = extract_solution(inp, vd2)
    math = objective_from_solution(inp, sol)
    check_objective_tolerance(math["total_cost_tnd"], cost1, tol=OBJ_TOL)
    report = {**r2, "method": "lexicographic", "stage1_obj": cost1,
              "stage2_obj": float(r2["obj"]), "cost_tnd": cost1,
              "solution": sol, "math_check": math, "kpis": sol["kpis"],
              "warnings": warnings}
    return report
