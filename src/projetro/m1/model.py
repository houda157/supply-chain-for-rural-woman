"""M1 scenario MILP (maths reference §3.3-3.6).

Builds the exact objective and constraints C1-C13 on an :class:`M1Inputs` table set.
Gurobi is the only solver; the restricted-license guard is applied in
``solve_m1`` via :func:`projetro.common.gurobi_utils.solve_and_report`.
"""

from __future__ import annotations

import math

from projetro.common.gurobi_utils import (
    LicenseCapacityError, configure_model, guard_model_size, solve_and_report,
)
from projetro.common.validation import ValidationError, check_objective_tolerance
from projetro.m1.inputs import M1Inputs


def _distance_km(a: tuple[float, float], b: tuple[float, float]) -> float:
    lon1, lat1 = a
    lon2, lat2 = b
    r = 6371.0
    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)
    h = (math.sin(dlat / 2) ** 2
         + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(dlon / 2) ** 2)
    return 2 * r * math.asin(math.sqrt(h))


def build_m1_model(inp: M1Inputs, *, variant: str = "expected", cvar_alpha: float = 0.90,
                   lambda_risk: float = 0.5, name: str = "M1"):
    import gurobipy as gp
    from gurobipy import GRB

    inp.validate()
    if variant not in {"expected", "worst", "cvar"}:
        raise ValueError("variant must be expected|worst|cvar")
    m = gp.Model(name)

    S, B, P, T = inp.scenarios, inp.blocks, inp.products, inp.periods
    K, sites = inp.zones, inp.sites
    hubs = inp.hubs()

    x_keys = [(s, b, h) for (s, b), hs in inp.allowed_hubs_b.items() for h in hs]
    post_keys = [(s, b) for (s, b), ok in inp.post_eligible.items() if ok]
    z_keys = [(s, k, h) for (s, k), hs in inp.allowed_hubs_k.items() for h in hs]

    y = m.addVars(sites, vtype=GRB.BINARY, name="y")
    x = m.addVars(x_keys, vtype=GRB.BINARY, name="x")
    xpost = m.addVars(post_keys, vtype=GRB.BINARY, name="xpost") if post_keys else {}
    u = m.addVars([(s, b) for s in S for b in B], vtype=GRB.BINARY, name="u")
    z = m.addVars(z_keys, vtype=GRB.BINARY, name="z")
    zbar = m.addVars([(s, k) for s in S for k in K], vtype=GRB.BINARY, name="zbar")
    I_keys = [(s, h, p, t) for s in S for h in hubs for p in P for t in T]
    I = m.addVars(I_keys, lb=0.0, name="I")
    q = m.addVars(I_keys, lb=0.0, name="q")
    v = m.addVars(I_keys, lb=0.0, name="v")

    Yexpr = {h: gp.quicksum(y[h, mm] for mm in inp.options(h)) for h in hubs}

    inc: dict[tuple[str, str], list[str]] = {}
    for (s, b, h) in x_keys:
        inc.setdefault((s, h), []).append(b)
    zinc: dict[tuple[str, str], list[str]] = {}
    for (s, k, h) in z_keys:
        zinc.setdefault((s, h), []).append(k)

    for h in hubs:
        m.addConstr(Yexpr[h] <= 1, name=f"C3_{h}")

    for s in S:
        for b in B:
            lhs = gp.quicksum(x[s, b, h] for h in inp.allowed_hubs_b.get((s, b), []))
            if (s, b) in post_keys:
                lhs = lhs + xpost[s, b]
            m.addConstr(lhs + u[s, b] == 1, name=f"C1_{s}_{b}")

    for (s, b, h) in x_keys:
        m.addConstr(x[s, b, h] <= float(inp.hub_available.get((s, h), True)) * Yexpr[h],
                    name=f"C2_{s}_{b}_{h}")

    for s in S:
        for h in hubs:
            for t in T:
                lhs = gp.quicksum(inp.sup.get((s, b, p, t), 0.0) * x[s, b, h]
                                  for b in inc.get((s, h), []) for p in P)
                rhs = gp.quicksum(inp.Q_in[h, mm] * y[h, mm] for mm in inp.options(h))
                m.addConstr(lhs <= rhs, name=f"C4_{s}_{h}_{t}")

    for s in S:
        for k in K:
            lhs = gp.quicksum(z[s, k, h] for h in inp.allowed_hubs_k.get((s, k), []))
            m.addConstr(lhs + zbar[s, k] == 1, name=f"C5a_{s}_{k}")

    for (s, k, h) in z_keys:
        m.addConstr(z[s, k, h] <= float(inp.hub_available.get((s, h), True)) * Yexpr[h],
                    name=f"C5b_{s}_{k}_{h}")

    for s in S:
        for h in hubs:
            for p in P:
                for idx, t in enumerate(T):
                    prev = T[idx - 1]
                    inflow = gp.quicksum(inp.sup.get((s, b, p, t), 0.0) * x[s, b, h]
                                         for b in inc.get((s, h), []))
                    m.addConstr(
                        I[s, h, p, t] - (1.0 - inp.delta_p[p]) * I[s, h, p, prev]
                        - inflow + q[s, h, p, t] == 0, name=f"C6_{s}_{h}_{p}_{t}")

    for s in S:
        for h in hubs:
            for p in P:
                for t in T:
                    rhs = gp.quicksum(inp.dem.get((s, k, p, t), 0.0) * z[s, k, h]
                                      for k in zinc.get((s, h), []))
                    m.addConstr(q[s, h, p, t] + v[s, h, p, t] == rhs, name=f"C7_{s}_{h}_{p}_{t}")

    for s in S:
        for h in hubs:
            for t in T:
                lhs = gp.quicksum(inp.vol_p[p] * I[s, h, p, t] for p in P)
                rhs = gp.quicksum(inp.G[h, mm] * y[h, mm] for mm in inp.options(h))
                m.addConstr(lhs <= rhs, name=f"C8_{s}_{h}_{t}")

    s0 = inp.baseline_scenario()
    for h in hubs:
        lhs = gp.quicksum(inp.S_tot.get((s0, b), 0.0) * x[s0, b, h]
                          for b in inc.get((s0, h), []))
        m.addConstr(lhs >= inp.v_min * Yexpr[h], name=f"C9_{h}")

    m.addConstr(gp.quicksum(inp.capex[h, mm] * y[h, mm] for (h, mm) in sites) <= inp.budget,
                name="C10")
    m.addConstr(gp.quicksum(Yexpr[h] for h in hubs) <= inp.h_max, name="C11")

    if inp.d_min_km > 0:
        for i, h1 in enumerate(hubs):
            for h2 in hubs[i + 1:]:
                if h1 in inp.site_xy and h2 in inp.site_xy:
                    if _distance_km(inp.site_xy[h1], inp.site_xy[h2]) < inp.d_min_km:
                        m.addConstr(Yexpr[h1] + Yexpr[h2] <= 1, name=f"C12_{h1}_{h2}")

    Fix = gp.quicksum(inp.f[h, mm] * y[h, mm] for (h, mm) in sites)
    R = {}
    for s in S:
        expr = gp.LinExpr()
        for b in B:
            St = inp.S_tot.get((s, b), 0.0)
            for h in inp.allowed_hubs_b.get((s, b), []):
                expr += (inp.tau_col.get((s, b, h), 0.0) + inp.c_hand) * St * x[s, b, h]
            if (s, b) in post_keys:
                expr += inp.post_cost.get((s, b), 0.0) * St * xpost[s, b]
            expr += inp.psi_sup * St * u[s, b]
        for k in K:
            for h in inp.allowed_hubs_k.get((s, k), []):
                for p in P:
                    for t in T:
                        expr += inp.tau_del.get((s, h, k), 0.0) * inp.dem.get((s, k, p, t), 0.0) * z[s, k, h]
        for h in hubs:
            for p in P:
                for t in T:
                    expr += inp.eta_p[p] * I[s, h, p, t] + inp.phi_p[p] * v[s, h, p, t]
        for k in K:
            for p in P:
                for t in T:
                    expr += inp.phi_p[p] * inp.dem.get((s, k, p, t), 0.0) * zbar[s, k]
        R[s] = expr

    if variant == "expected":
        objective = Fix + gp.quicksum(inp.prob[s] * R[s] for s in S)
    elif variant == "worst":
        eta_w = m.addVar(lb=-GRB.INFINITY, name="eta_w")
        for s in S:
            m.addConstr(eta_w >= R[s], name=f"worst_{s}")
        objective = Fix + eta_w
    else:
        xi = m.addVar(lb=-GRB.INFINITY, name="xi")
        w = m.addVars(S, lb=0.0, name="w")
        for s in S:
            m.addConstr(w[s] >= R[s] - xi, name=f"cvar_{s}")
        cvar = xi + (1.0 / (1.0 - cvar_alpha)) * gp.quicksum(inp.prob[s] * w[s] for s in S)
        objective = Fix + (1.0 - lambda_risk) * gp.quicksum(inp.prob[s] * R[s] for s in S) \
            + lambda_risk * cvar

    m.setObjective(objective, GRB.MINIMIZE)
    m.update()
    return m, {"y": y, "x": x, "xpost": xpost, "u": u, "z": z, "zbar": zbar,
               "I": I, "q": q, "v": v, "R": R, "Yexpr": Yexpr}


def _val(var) -> float:
    try:
        return float(var.X)
    except Exception:
        return 0.0


def _recompute_scenario_cost(inp: M1Inputs, vd: dict, s: str) -> float:
    """Evaluate R_s from the solution variables (for the objective cross-check)."""
    x, xpost, u, z, zbar = vd["x"], vd["xpost"], vd["u"], vd["z"], vd["zbar"]
    I, q, v = vd["I"], vd["q"], vd["v"]
    total = 0.0
    for b in inp.blocks:
        St = inp.S_tot.get((s, b), 0.0)
        for h in inp.allowed_hubs_b.get((s, b), []):
            total += (inp.tau_col.get((s, b, h), 0.0) + inp.c_hand) * St * _val(x[s, b, h])
        if (s, b) in xpost:
            total += inp.post_cost.get((s, b), 0.0) * St * _val(xpost[s, b])
        total += inp.psi_sup * St * _val(u[s, b])
    for k in inp.zones:
        for h in inp.allowed_hubs_k.get((s, k), []):
            for p in inp.products:
                for t in inp.periods:
                    total += (inp.tau_del.get((s, h, k), 0.0)
                              * inp.dem.get((s, k, p, t), 0.0) * _val(z[s, k, h]))
    for h in inp.hubs():
        for p in inp.products:
            for t in inp.periods:
                total += (inp.eta_p[p] * _val(I[s, h, p, t])
                          + inp.phi_p[p] * _val(v[s, h, p, t]))
    for k in inp.zones:
        for p in inp.products:
            for t in inp.periods:
                total += inp.phi_p[p] * inp.dem.get((s, k, p, t), 0.0) * _val(zbar[s, k])
    return total


def objective_from_solution(inp: M1Inputs, sol: dict) -> dict:
    """Recompute Fix + sum_s prob_s R_s strictly from the reported M1 outputs.

    This mirrors maths reference §3.4 term by term, independently of the
    internal Gurobi expressions, so it is a real check that the optimizer solved
    the documented model.
    """
    open_pairs = {(h["hub_id"], h.get("build_option")) for h in sol["hubs_open"]}
    open_hubs = {h for h, _m in open_pairs}
    fix = sum(inp.f[h, m] for (h, m) in inp.sites if (h, m) in open_pairs)

    block_a = {(r["scenario_id"], r["block_id"]): r["hub_id"]
               for r in sol["block_assignment"]}
    zone_a = {(r["scenario_id"], r["zone_id"]): r["hub_id"]
              for r in sol["zone_assignment"]}
    flows = {(r["scenario_id"], r["hub_id"], r["product_id"], r["m1_period_id"]): r
             for r in sol["flows"]}

    comps = {}
    for s in inp.scenarios:
        c_col = c_post = c_unsup = c_del = c_hold = c_unmet = 0.0
        for b in inp.blocks:
            a = block_a.get((s, b), "UNSERVED")
            st = inp.S_tot.get((s, b), 0.0)
            if a == "POST":
                c_post += inp.post_cost.get((s, b), 0.0) * st
            elif a == "UNSERVED":
                c_unsup += inp.psi_sup * st
            else:
                c_col += (inp.tau_col.get((s, b, a), 0.0) + inp.c_hand) * st
        for k in inp.zones:
            a = zone_a.get((s, k), "UNSERVED")
            dk = sum(inp.dem.get((s, k, p, t), 0.0)
                     for p in inp.products for t in inp.periods)
            if a == "UNSERVED":
                c_unmet += sum(inp.phi_p[p] * inp.dem.get((s, k, p, t), 0.0)
                               for p in inp.products for t in inp.periods)
            else:
                c_del += inp.tau_del.get((s, a, k), 0.0) * dk
        for h in inp.hubs():
            for p in inp.products:
                for t in inp.periods:
                    f = flows.get((s, h, p, t))
                    if not f:
                        continue
                    c_hold += inp.eta_p[p] * float(f["inventory_kg"])
                    c_unmet += inp.phi_p[p] * float(f["unmet_kg"])
        r = c_col + c_post + c_unsup + c_del + c_hold + c_unmet
        comps[s] = {"collection": c_col, "postal": c_post, "unserved_supply": c_unsup,
                    "delivery": c_del, "holding": c_hold, "unmet_demand": c_unmet,
                    "R_s": r}
    expected = fix + sum(inp.prob[s] * comps[s]["R_s"] for s in inp.scenarios)
    return {"fix": fix, "components": comps, "expected_total_tnd": expected}


def extract_solution(inp: M1Inputs, vd: dict) -> dict:
    y, x, xpost, u, z, zbar = vd["y"], vd["x"], vd["xpost"], vd["u"], vd["z"], vd["zbar"]
    I, q, v = vd["I"], vd["q"], vd["v"]

    hubs_open = [{"hub_id": h, "build_option": mm, "open": 1,
                  "lon": inp.site_xy.get(h, (None, None))[0],
                  "lat": inp.site_xy.get(h, (None, None))[1]}
                 for (h, mm) in inp.sites if _val(y[h, mm]) > 0.5]
    hub_caps = [{"hub_id": h, "build_option": mm,
                 "lon": inp.site_xy.get(h, (None, None))[0],
                 "lat": inp.site_xy.get(h, (None, None))[1],
                 "inbound_kg_per_period": inp.Q_in[h, mm],
                 "storage_m3": inp.G[h, mm],
                 "fixed_tnd_per_year": inp.f[h, mm], "capex_tnd": inp.capex[h, mm]}
                for (h, mm) in inp.sites if _val(y[h, mm]) > 0.5]

    block_assign, post_assign = [], []
    for s in inp.scenarios:
        for b in inp.blocks:
            chosen = "UNSERVED"
            for h in inp.allowed_hubs_b.get((s, b), []):
                if _val(x[s, b, h]) > 0.5:
                    chosen = h
                    break
            if chosen == "UNSERVED" and (s, b) in xpost and _val(xpost[s, b]) > 0.5:
                chosen = "POST"
            block_assign.append({"scenario_id": s, "block_id": b, "hub_id": chosen})
            post_assign.append({"scenario_id": s, "block_id": b,
                                "post_eligible": bool(inp.post_eligible.get((s, b), False)),
                                "post_assigned": chosen == "POST"})

    zone_assign = []
    for s in inp.scenarios:
        for k in inp.zones:
            chosen = "UNSERVED"
            for h in inp.allowed_hubs_k.get((s, k), []):
                if _val(z[s, k, h]) > 0.5:
                    chosen = h
                    break
            zone_assign.append({"scenario_id": s, "zone_id": k, "hub_id": chosen})

    flows = []
    for s in inp.scenarios:
        for h in inp.hubs():
            for p in inp.products:
                for t in inp.periods:
                    flows.append({"scenario_id": s, "hub_id": h, "product_id": p,
                                  "m1_period_id": t,
                                  "inventory_kg": _val(I[s, h, p, t]),
                                  "dispatched_kg": _val(q[s, h, p, t]),
                                  "unmet_kg": _val(v[s, h, p, t])})

    sup_cov = dem_cov = post_share = 0.0
    tot_sup = sum(inp.S_tot.values())
    tot_dem = sum(inp.dem.values())
    for s in inp.scenarios:
        ss = sum(inp.S_tot.get((s, b), 0.0) for b in inp.blocks)
        served = sum(inp.S_tot.get((s, b), 0.0) * (1.0 - _val(u[s, b])) for b in inp.blocks)
        dq = sum(_val(q[s, h, p, t]) for h in inp.hubs() for p in inp.products for t in inp.periods)
        sd = sum(inp.dem.get((s, k, p, t), 0.0) for k in inp.zones for p in inp.products for t in inp.periods)
        post = sum(inp.S_tot.get((s, b), 0.0) * _val(xpost[s, b])
                   for (s2, b) in xpost if s2 == s)
        sup_cov += inp.prob[s] * (served / ss if ss > 0 else 0.0)
        dem_cov += inp.prob[s] * (dq / sd if sd > 0 else 0.0)
        post_share += inp.prob[s] * (post / ss if ss > 0 else 0.0)

    fix = sum(inp.f[h, mm] * _val(y[h, mm]) for (h, mm) in inp.sites)
    expected = fix + sum(inp.prob[s] * _recompute_scenario_cost(inp, vd, s)
                         for s in inp.scenarios)

    return {
        "hubs_open": hubs_open,
        "hub_capacities": hub_caps,
        "block_assignment": block_assign,
        "zone_assignment": zone_assign,
        "post_assignment": post_assign,
        "flows": flows,
        "kpis": {
            "supply_coverage": sup_cov,
            "demand_coverage": dem_cov,
            "post_share": post_share,
            "fix_tnd_per_year": fix,
            "expected_total_tnd": expected,
        },
        "expected_total_tnd": expected,
    }


def solve_m1(inp: M1Inputs, *, variant: str = "expected", cvar_alpha: float = 0.90,
             lambda_risk: float = 0.5, mip_gap: float | None = None,
             time_limit_s: float | None = None, threads: int | None = None,
             quiet: bool = False, log_path: str | None = None) -> dict:
    m, vd = build_m1_model(inp, variant=variant, cvar_alpha=cvar_alpha,
                           lambda_risk=lambda_risk)
    configure_model(m, name="M1", mip_gap=mip_gap, time_limit_s=time_limit_s,
                    threads=threads, quiet=quiet, log_path=log_path)
    report = solve_and_report(m)
    if report["sol_count"] <= 0:
        report["solution"] = None
        return report
    solution = extract_solution(inp, vd)
    math = objective_from_solution(inp, solution)
    solution["math_check"] = math
    solution["cost_components"] = math["components"]
    solution["expected_total_tnd"] = math["expected_total_tnd"]
    if variant == "expected":
        check_objective_tolerance(math["expected_total_tnd"], report["obj"])
    report["solution"] = solution
    report["kpis"] = solution["kpis"]
    return report
