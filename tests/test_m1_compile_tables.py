import json
from pathlib import Path

import pandas as pd
import pytest

from projetro.common.config import DataConfig
from projetro.common.gurobi_utils import gurobi_available
from projetro.m1.build_from_data import load_params
from projetro.m1.compile_tables import CompileBlocked, compile_blockers, compile_m1_tables
from projetro.m1.inputs import build_inputs_from_frames
from projetro.m1.model import solve_m1


def _p(params):
    params.setdefault("eps0", 0.2)
    params.setdefault("d_forest_max_km", 7.5)
    params.setdefault("cap0", 440.0)
    return params


def _fixture(tmp_path) -> DataConfig:
    proc = tmp_path / "processed"
    (proc / "grid").mkdir(parents=True)
    (proc / "m1").mkdir(parents=True)
    con = tmp_path / "contracts"
    con.mkdir()
    (tmp_path / "scenarios").mkdir()

    pd.DataFrame({
        "block_id": ["B1", "B2"],
        "left": [8.0, 8.1], "bottom": [36.0, 36.0],
        "right": [8.1, 8.2], "top": [36.1, 36.1],
        "width_deg": [0.1, 0.1], "depth": [0, 0],
        "female_15_64": [500.0, 500.0]}).to_csv(proc / "grid" / "adaptive_grid.csv", index=False)

    pd.DataFrame({"block_id": ["B1", "B2"], "zone_id": ["Z1", "Z1"],
                  "dist_to_forest_km": [2.0, 3.0],
                  "dist_to_post_km": [5.0, 6.0]}).to_csv(proc / "m1" / "block_context.csv",
                                                         index=False)
    pd.DataFrame({"block_id": ["B1", "B1", "B2", "B2"],
                  "hub_id": ["H1", "H2", "H1", "H2"],
                  "distance_km": [10.0, 20.0, 12.0, 22.0],
                  "time_h": [0.2, 0.4, 0.25, 0.45],
                  "road_available": [True, True, True, True]}).to_csv(
        proc / "m1" / "block_hub_distances.csv", index=False)
    pd.DataFrame({"zone_id": ["Z1", "Z1"], "hub_id": ["H1", "H2"],
                  "distance_km": [15.0, 25.0], "time_h": [0.3, 0.5],
                  "road_available": [True, True]}).to_csv(
        proc / "m1" / "zone_hub_distances.csv", index=False)
    pd.DataFrame({"zone_id": ["Z1"], "population": [10000]}).to_csv(
        proc / "m1" / "zone_population.csv", index=False)

    pd.DataFrame({
        "producer_id": ["P1", "P2", "P3"], "block_id": ["B1", "B1", "B2"],
        "governorate": ["X"] * 3, "delegation": ["Y"] * 3, "imada_sector": ["Z"] * 3,
        "lat": [36.0] * 3, "lon": [8.0] * 3, "harvest_zone_id": ["Z1"] * 3,
        "is_active": [True] * 3, "registered_year": [2024] * 3, "notes": [""] * 3,
    }).to_csv(con / "producer_registry.csv", index=False)

    pd.DataFrame([
        dict(harvest_zone_id="Z1", product_id="P1", m1_period_id=t, species_area_ha=100.0,
             sustainable_yield_kg_per_ha=10.0, accessible_share=0.5, rotation_share=0.5,
             protected_flag=False, climate_factor_base=1.0, burn_share_base=0.0,
             source="fixture", date="2026-01-01")
        for t in ["2026-01", "2026-02"]]).to_csv(con / "harvest_zone_params.csv", index=False)
    pd.DataFrame({"product_id": ["P1", "P1"], "m1_period_id": ["2026-01", "2026-02"],
                  "season_weight": [0.5, 0.5]}).to_csv(con / "seasonal_profile.csv",
                                                       index=False)
    pd.DataFrame({"scenario_id": ["S0", "S1"], "description": ["base", "stress"],
                  "closure_severity": ["none", "moderate"],
                  "hub_availability_json": ["{}", "{}"], "prob_s": [0.6, 0.4]}).to_csv(
        con / "scenario_probabilities.csv", index=False)
    pd.DataFrame({"zone_id": ["Z1", "Z1"], "product_id": ["P1", "P1"],
                  "m1_period_id": ["2026-01", "2026-02"], "contract_demand_kg": [0.0, 0.0],
                  "source": ["fixture", "fixture"], "date": ["2026-01-01"] * 2}).to_csv(
        con / "buyer_contract_demand.csv", index=False)
    pd.DataFrame({"zone_id": ["Z1"], "year": [2026], "pen_max": [0.3], "p_d": [0.5],
                  "q_d": [2.0], "gamma": [1.0], "current_pen": [0.05]}).to_csv(
        con / "penetration_profile.csv", index=False)

    site_cols = dict(lat=36.6, lon=8.5, existing_building_area_m2=0.0, land_cost_tnd=0.0,
                     building_unit_cost_tnd_per_m2=1000.0, water_availability=True,
                     dist_to_oued_m=500.0, slope_pct_p90=10.0, land_cover_class="forest",
                     protected_flag=False, dist_to_road_m=150.0,
                     access_work_cost_tnd=0.0, electricity_connection_cost_tnd=0.0,
                     source="fixture", date="2026-01-01")
    pd.DataFrame([dict(hub_id="H1", build_option="new_small", **site_cols),
                  dict(hub_id="H2", build_option="new_small", **site_cols)]).to_csv(
        con / "candidate_sites.csv", index=False)

    q = []
    for o, d, rate in [("B1", "H1", 0.001), ("B1", "H2", 0.0012),
                       ("B2", "H1", 0.0011), ("B2", "H2", 0.001),
                       ("H1", "Z1", 0.001), ("H2", "Z1", 0.0012)]:
        q.append(dict(origin_id=o, destination_id=d, mode="truck",
                      road_cost_rate_tnd_per_kg_km=rate, fixed_trip_cost_tnd=10.0,
                      source="fixture", date="2026-01-01"))
    pd.DataFrame(q).to_csv(con / "transport_quotes.csv", index=False)

    params = _p({
        "crf_rate": 0.1, "crf_years": 10,
        "opex_fix_tnd_per_year": {"new_small": 100.0},
        "site_design": {"new_small": {"area_m2": 100.0,
                                      "inbound_kg_per_period": 5000.0,
                                      "storage_m3": 100.0}},
        "cons_p": {"P1": 2.0}, "zeta_s": {"S0": 1.0, "S1": 1.0},
        "scenario_supply_factor": {"S0": 1.0, "S1": 0.8}, "year": 2026,
        "d_max_post_km": 30.0, "post_weight_kg": 2.0, "post_products": ["P1"],
        "post_penalty_tnd_per_kg": 0.5,
        "trip_payload_kg": 500.0, "trip_load_factor": 0.8,
        "L_max_km": 100.0, "knn": 2,
        "g_max_percent": 30.0, "d_flood_m": 100.0, "forbidden_land_cover": [],
        "d_road_max_m": 1000.0, "min_retrofit_area_m2": 50.0, "allow_new_build": True,
        "budget": 10000000.0, "h_max": 2, "v_min": 0.0, "d_min_km": 0.0,
        "vol_p": {"P1": 0.002}, "delta_p": 0.02, "holding_cost_kg": 0.1,
        "handling_cost": 0.02, "unserved_penalty_supply": 50.0,
        "unserved_penalty_demand": 100.0,
    })
    (proc / "m1" / "compile_params.json").write_text(json.dumps(params), encoding="utf-8")
    return DataConfig(data_root=tmp_path, contracts_dir=con,
                      processed_dir=proc, scenarios_dir=tmp_path / "scenarios")


def test_compile_blockers_lists_gaps(tmp_path):
    cfg = DataConfig(data_root=tmp_path, contracts_dir=tmp_path / "contracts",
                     processed_dir=tmp_path / "processed", scenarios_dir=tmp_path)
    blockers = compile_blockers(cfg)
    assert any("block_context.csv" in b for b in blockers)
    assert any("producer_registry" in b for b in blockers)
    with pytest.raises(CompileBlocked):
        compile_m1_tables(cfg)


def test_compile_end_to_end(tmp_path):
    cfg = _fixture(tmp_path)
    res = compile_m1_tables(cfg, out_dir=tmp_path / "processed" / "m1")
    assert set(res.tables) >= {"sup", "dem", "tau_col", "tau_del", "allowed_b",
                               "allowed_k", "sites", "post"}
    assert len(res.tables["sites"]) == 2
    assert res.tables["sup"]["supply_kg"].sum() > 0
    assert (tmp_path / "processed" / "m1" / "params.json").exists()

    inp = build_inputs_from_frames(
        sup_df=res.tables["sup"], dem_df=res.tables["dem"],
        tau_col_df=res.tables["tau_col"], tau_del_df=res.tables["tau_del"],
        allowed_b_df=res.tables["allowed_b"], allowed_k_df=res.tables["allowed_k"],
        sites_df=res.tables["sites"], post_df=res.tables.get("post"),
        params=res.params)
    inp.validate()
    if gurobi_available():
        rep = solve_m1(inp, quiet=True)
        assert rep["status_name"] == "OPTIMAL"
        assert len(rep["solution"]["hubs_open"]) >= 1


def test_written_params_reload(tmp_path):
    cfg = _fixture(tmp_path)
    compile_m1_tables(cfg, out_dir=tmp_path / "processed" / "m1")
    params = load_params(cfg)
    assert isinstance(params["hub_available"], dict)
    assert all(isinstance(k, tuple) for k in params["hub_available"])
