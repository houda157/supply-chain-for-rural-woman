import json
from pathlib import Path

import pandas as pd
import pytest

from projetro.common.config import DataConfig
from projetro.common.gurobi_utils import gurobi_available
from projetro.common.io import MissingDataError
from projetro.m1.build_from_data import audit, build_from_data, write_readiness
from projetro.m1.demo import make_demo_inputs

PROJECT_ROOT = Path(__file__).resolve().parents[1]
EXPECTED = 4_122_582.0


def test_audit_reports_missing_canonical_tables(tmp_path):
    cfg = DataConfig.from_env(PROJECT_ROOT)
    r = write_readiness(cfg, tmp_path / "readiness.json")
    assert (tmp_path / "readiness.json").exists()
    assert not r.ready
    assert any("sup.csv" in b for b in r.blockers)
    assert any("params.json" in b for b in r.blockers)


def _write_canonical(tmp_path, inp) -> DataConfig:
    proc = tmp_path / "processed"
    (proc / "grid").mkdir(parents=True)
    (proc / "m1").mkdir(parents=True)
    (tmp_path / "contracts").mkdir()
    (tmp_path / "scenarios").mkdir()

    half = EXPECTED / 2.0
    pd.DataFrame({"block_id": inp.blocks,
                  "female_15_64": [half] * len(inp.blocks)}).to_csv(
        proc / "grid" / "adaptive_grid.csv", index=False)

    m1 = proc / "m1"
    pd.DataFrame(
        [dict(scenario_id=s, block_id=b, product_id=p, m1_period_id=t, supply_kg=v)
         for (s, b, p, t), v in inp.sup.items()]).to_csv(m1 / "sup.csv", index=False)
    pd.DataFrame(
        [dict(scenario_id=s, zone_id=k, product_id=p, m1_period_id=t, demand_kg=v)
         for (s, k, p, t), v in inp.dem.items()]).to_csv(m1 / "dem.csv", index=False)
    pd.DataFrame(
        [dict(scenario_id=s, block_id=b, hub_id=h, cost_tnd_per_kg=v)
         for (s, b, h), v in inp.tau_col.items()]).to_csv(m1 / "tau_col.csv", index=False)
    pd.DataFrame(
        [dict(scenario_id=s, hub_id=h, zone_id=k, cost_tnd_per_kg=v)
         for (s, h, k), v in inp.tau_del.items()]).to_csv(m1 / "tau_del.csv", index=False)
    pd.DataFrame(
        [dict(scenario_id=s, block_id=b, hub_id=h)
         for (s, b), hubs in inp.allowed_hubs_b.items() for h in hubs]).to_csv(
        m1 / "allowed_b.csv", index=False)
    pd.DataFrame(
        [dict(scenario_id=s, zone_id=k, hub_id=h)
         for (s, k), hubs in inp.allowed_hubs_k.items() for h in hubs]).to_csv(
        m1 / "allowed_k.csv", index=False)
    pd.DataFrame(
        [dict(hub_id=h, build_option=m,
              fixed_tnd_per_year=inp.f[h, m],
              inbound_capacity_kg_per_period=inp.Q_in[h, m],
              storage_capacity_m3=inp.G[h, m],
              capex_tnd=inp.capex[h, m],
              lon=inp.site_xy[h][0], lat=inp.site_xy[h][1])
         for (h, m) in inp.sites]).to_csv(m1 / "sites.csv", index=False)

    params = {
        "vol_p": inp.vol_p, "c_hand": inp.c_hand, "psi_sup": inp.psi_sup,
        "phi_p": inp.phi_p, "eta_p": inp.eta_p, "delta_p": inp.delta_p,
        "prob": inp.prob, "budget": inp.budget, "h_max": inp.h_max,
        "v_min": inp.v_min, "d_min_km": inp.d_min_km,
        "allow_new_build": inp.allow_new_build,
        "hub_available": [{"scenario_id": s, "hub_id": h, "available": v}
                          for (s, h), v in inp.hub_available.items()],
    }
    (m1 / "params.json").write_text(json.dumps(params), encoding="utf-8")
    return DataConfig(data_root=tmp_path, contracts_dir=tmp_path / "contracts",
                      processed_dir=proc, scenarios_dir=tmp_path / "scenarios")


def test_build_from_canonical_tables_roundtrips(tmp_path):
    demo = make_demo_inputs()
    cfg = _write_canonical(tmp_path, demo)
    r = audit(cfg)
    assert r.ready, r.blockers
    inp = build_from_data(cfg)
    assert inp.blocks == demo.blocks
    assert inp.h_max == demo.h_max
    inp.validate()
    if gurobi_available():
        from projetro.m1.model import solve_m1
        rep = solve_m1(inp, quiet=True)
        assert rep["status_name"] == "OPTIMAL"


def test_build_refuses_when_not_ready(tmp_path):
    cfg = DataConfig.from_env(PROJECT_ROOT)
    with pytest.raises(MissingDataError):
        build_from_data(cfg)
