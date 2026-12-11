from __future__ import annotations

import json

import pandas as pd

from projetro.common.config import DataConfig
from projetro.m2.model import solve_m2
from projetro.m2.readiness import audit_m2, build_m2_inputs


def _cfg(tmp_path) -> DataConfig:
    (tmp_path / "contracts").mkdir()
    (tmp_path / "processed" / "m1").mkdir(parents=True)
    (tmp_path / "processed" / "m2").mkdir(parents=True)
    return DataConfig(data_root=tmp_path, contracts_dir=tmp_path / "contracts",
                      processed_dir=tmp_path / "processed",
                      scenarios_dir=tmp_path / "scenarios")


def test_audit_reports_missing_everything(tmp_path):
    cfg = _cfg(tmp_path)
    r = audit_m2(cfg, run_dir=tmp_path / "run")
    assert not r.ready
    assert any("producer_registry.csv" in b for b in r.blockers)
    assert any("m2_params.json" in b for b in r.blockers)


def test_build_from_real_like_files(tmp_path):
    cfg = _cfg(tmp_path)
    run = tmp_path / "run"
    run.mkdir()

    pd.DataFrame({"producer_id": ["P1", "P2"], "block_id": ["B1", "B2"]}).to_csv(
        cfg.contracts_dir / "producer_registry.csv", index=False)
    pd.DataFrame({
        "producer_id": ["P1", "P2"], "product_id": ["FIG", "FIG"],
        "week_id": ["2026-W01", "2026-W01"], "offer_kg": [100.0, 100.0],
        "grade": ["A", "B"], "pool": ["shared", "shared"],
    }).to_csv(cfg.contracts_dir / "declared_offers.csv", index=False)
    pd.DataFrame({
        "order_id": ["O1"], "product_id": ["FIG"], "zone_id": ["Z1"],
        "quantity_kg": [120.0], "deadline_week_id": ["2026-W01"],
        "min_grade": ["B"], "order_price_tnd_per_kg": [2.0],
    }).to_csv(cfg.contracts_dir / "group_orders.csv", index=False)

    pd.DataFrame({"block_id": ["B1", "B2"], "zone_id": ["Z1", "Z1"]}).to_csv(
        cfg.processed_dir / "m1" / "block_context.csv", index=False)
    (cfg.processed_dir / "m2" / "m2_params.json").write_text(json.dumps({
        "s_max": 0.6, "max_lead_weeks": 2, "chi_buy": False,
        "grade_rank": {"A": 3, "B": 2, "C": 1},
        "unserved_penalty_tnd_per_kg": 5.0, "mode": "lexicographic",
        "lam_eq": 1.0, "cost_tol_rel": 1e-6, "scenario_id": "S0",
    }), encoding="utf-8")

    pd.DataFrame({"hub_id": ["H1"], "open": [1]}).to_csv(run / "hubs_open.csv", index=False)
    pd.DataFrame({
        "scenario_id": ["S0", "S0"], "producer_id": ["P1", "P2"],
        "block_id": ["B1", "B2"], "hub_id": ["H1", "H1"],
    }).to_csv(run / "producer_attachment.csv", index=False)
    pd.DataFrame({
        "scenario_id": ["S0", "S0"], "block_id": ["B1", "B2"],
        "product_id": ["FIG", "FIG"], "m1_period_id": ["2026-W01", "2026-W01"],
        "supply_kg": [100.0, 80.0],
    }).to_csv(run / "supply_forecast.csv", index=False)
    pd.DataFrame({
        "scenario_id": ["S0", "S0"], "origin_id": ["B1", "B2"],
        "destination_id": ["H1", "H1"], "cost_tnd_per_kg": [0.8, 0.9],
        "leg": ["collection", "collection"],
    }).to_csv(run / "transport_estimates.csv", index=False)

    assert audit_m2(cfg, run_dir=run).ready
    inp = build_m2_inputs(cfg, run_dir=run)
    assert inp.quota[("Z1", "FIG", "2026-W01")] == 180.0
    assert inp.alloc_cost[("P1", "FIG", "2026-W01")] == 0.8
    assert inp.producer_hub == {"P1": "H1", "P2": "H1"}

    r = solve_m2(inp)
    assert r["status_name"] == "OPTIMAL"
    orders = {o["order_id"]: o for o in r["solution"]["order_summary"]}
    assert orders["O1"]["served_kg"] == 120.0
    assert orders["O1"]["unserved_kg"] == 0.0
