"""Deterministic M2 demo fixture (no external data, solver smoke test)."""

from __future__ import annotations

from projetro.m2.inputs import M2Inputs


def make_demo_inputs() -> M2Inputs:
    periods = ["2026-W01", "2026-W02", "2026-W03", "2026-W04"]
    offers = {
        ("PR1", "FIG", "2026-W01"): 120.0,
        ("PR1", "FIG", "2026-W02"): 80.0,
        ("PR2", "FIG", "2026-W01"): 100.0,
        ("PR3", "OLIVE", "2026-W01"): 90.0,
        ("PR3", "OLIVE", "2026-W02"): 60.0,
        ("PR4", "OLIVE", "2026-W01"): 60.0,
    }
    orders = {
        "O1": {"product_id": "FIG", "zone_id": "Z1", "quantity_kg": 150.0,
               "deadline_week_id": "2026-W02", "min_grade": "B",
               "order_price_tnd_per_kg": 2.0, "penalty_tnd_per_kg": 6.0},
        "O2": {"product_id": "OLIVE", "zone_id": "Z2", "quantity_kg": 100.0,
               "deadline_week_id": "2026-W03", "min_grade": "A",
               "order_price_tnd_per_kg": 3.0, "penalty_tnd_per_kg": 4.0},
    }
    alloc_cost = {}
    for t in periods:
        alloc_cost[("PR1", "FIG", t)] = 0.8
        alloc_cost[("PR2", "FIG", t)] = 0.9
        alloc_cost[("PR3", "OLIVE", t)] = 1.1
        alloc_cost[("PR4", "OLIVE", t)] = 1.2
    quota = {
        ("Z1", "FIG", "2026-W01"): 200.0,
        ("Z1", "FIG", "2026-W02"): 200.0,
        ("Z2", "OLIVE", "2026-W01"): 90.0,
        ("Z2", "OLIVE", "2026-W02"): 60.0,
    }
    return M2Inputs(
        offers=offers,
        orders=orders,
        producer_zone={"PR1": "Z1", "PR2": "Z1", "PR3": "Z2", "PR4": "Z2"},
        producer_hub={"PR1": "HUB_A", "PR2": "HUB_A", "PR3": "HUB_B", "PR4": "HUB_B"},
        grades={("PR1", "FIG"): "A", ("PR2", "FIG"): "B",
                ("PR3", "OLIVE"): "A", ("PR4", "OLIVE"): "A"},
        alloc_cost=alloc_cost,
        quota=quota,
        open_hubs={"HUB_A", "HUB_B"},
        periods=periods,
        params={"s_max": 0.60, "max_lead_weeks": 3, "chi_buy": False,
                "unserved_penalty_tnd_per_kg": 5.0, "mode": "lexicographic",
                "lam_eq": 1.0, "cost_tol_rel": 1e-6},
        meta={"kind": "demo"},
    )
