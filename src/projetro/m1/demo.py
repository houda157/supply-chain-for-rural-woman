"""Small, explicit M1 instance used ONLY for solver tests and a license smoke run.

This is a hand-built fixture, not project data. It exists so ``run_m1 --demo``
works before the [T] team tables arrive and under the restricted Gurobi license.
"""

from __future__ import annotations

from projetro.m1.inputs import M1Inputs


def make_demo_inputs() -> M1Inputs:
    S = ["S0", "S1"]
    B = ["B1", "B2"]
    P = ["P1"]
    T = ["T1", "T2"]
    K = ["K1"]
    sites = [("H1", "retrofit"), ("H2", "new_small")]

    sup, S_tot = {}, {}
    for s in S:
        factor = 0.9 if s == "S1" else 1.0
        for b, base in (("B1", 100.0), ("B2", 80.0)):
            for t in T:
                sup[(s, b, "P1", t)] = base * factor
            S_tot[(s, b)] = 2.0 * base * factor

    dem = {}
    for s in S:
        factor = 0.9 if s == "S1" else 1.0
        for t in T:
            dem[(s, "K1", "P1", t)] = 150.0 * factor

    tau_col = {}
    tau_del = {}
    allowed_b, allowed_k = {}, {}
    hub_avail = {}
    for s in S:
        for b in B:
            allowed_b[(s, b)] = ["H1", "H2"]
            for h, rate in (("H1", 0.010), ("H2", 0.020)):
                tau_col[(s, b, h)] = rate
        allowed_k[(s, "K1")] = ["H1", "H2"]
        for h, rate in (("H1", 0.005), ("H2", 0.008)):
            tau_del[(s, h, "K1")] = rate
        for h in ("H1", "H2"):
            hub_avail[(s, h)] = True

    return M1Inputs(
        blocks=B, products=P, periods=T, scenarios=S, zones=K, sites=sites,
        sup=sup, S_tot=S_tot, dem=dem, tau_col=tau_col, tau_del=tau_del,
        allowed_hubs_b=allowed_b, allowed_hubs_k=allowed_k,
        post_eligible={}, post_cost={},
        f={("H1", "retrofit"): 100.0, ("H2", "new_small"): 300.0},
        Q_in={("H1", "retrofit"): 500.0, ("H2", "new_small"): 500.0},
        G={("H1", "retrofit"): 100.0, ("H2", "new_small"): 100.0},
        vol_p={"P1": 0.002},
        capex={("H1", "retrofit"): 100000.0, ("H2", "new_small"): 200000.0},
        hub_available=hub_avail,
        c_hand=0.02, psi_sup=5.0,
        phi_p={"P1": 10.0}, eta_p={"P1": 0.1}, delta_p={"P1": 0.02},
        prob={"S0": 0.7, "S1": 0.3},
        budget=300000.0, h_max=1, v_min=0.0, d_min_km=0.0,
        site_xy={"H1": (9.0, 36.5), "H2": (9.1, 36.6)},
        allow_new_build=True,
        meta={"kind": "demo_fixture", "not_real_data": True},
    )
