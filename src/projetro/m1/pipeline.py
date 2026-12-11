"""M1 pipeline: solve a prepared instance and write the canonical §3.7 outputs."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from projetro.m1.inputs import M1Inputs
from projetro.m1.model import solve_m1

SOLVER_FIELDS = ("status_name", "obj", "bound", "mip_gap", "runtime_s", "sol_count")


def run_m1(inp: M1Inputs, *, variant: str = "expected", run_dir: str | Path | None = None,
           producer_registry: pd.DataFrame | None = None, **solve_kwargs) -> dict:
    report = solve_m1(inp, variant=variant, **solve_kwargs)
    if run_dir is not None and report.get("solution") is not None:
        report["written"] = write_m1_outputs(report, run_dir, inp,
                                             producer_registry=producer_registry)
    return report


def _write(df: pd.DataFrame, run: Path, name: str) -> str:
    p = run / f"{name}.csv"
    df.to_csv(p, index=False)
    return str(p)


def write_m1_outputs(report: dict, run_dir: str | Path, inp: M1Inputs | None = None,
                     *, producer_registry: pd.DataFrame | None = None) -> dict:
    run = Path(run_dir)
    run.mkdir(parents=True, exist_ok=True)
    sol = report["solution"]
    out = {}
    for name in ("hubs_open", "hub_capacities", "block_assignment", "zone_assignment",
                 "post_assignment", "flows"):
        out[name] = _write(pd.DataFrame(sol.get(name, [])), run, name)

    if sol.get("cost_components"):
        rows = [{"scenario_id": s, **c} for s, c in sol["cost_components"].items()]
        out["cost_components"] = _write(pd.DataFrame(rows), run, "cost_components")

    if inp is not None:
        sup = pd.DataFrame(
            [{"scenario_id": s, "block_id": b, "product_id": p, "m1_period_id": t,
              "supply_kg": v} for (s, b, p, t), v in inp.sup.items()])
        dem = pd.DataFrame(
            [{"scenario_id": s, "zone_id": k, "product_id": p, "m1_period_id": t,
              "demand_kg": v} for (s, k, p, t), v in inp.dem.items()])
        tr = [{"scenario_id": s, "origin_id": b, "destination_id": h,
               "cost_tnd_per_kg": v, "leg": "collection"}
              for (s, b, h), v in inp.tau_col.items()]
        tr += [{"scenario_id": s, "origin_id": h, "destination_id": k,
                "cost_tnd_per_kg": v, "leg": "delivery"}
               for (s, h, k), v in inp.tau_del.items()]
        out["supply_forecast"] = _write(sup, run, "supply_forecast")
        out["demand_forecast"] = _write(dem, run, "demand_forecast")
        out["transport_estimates"] = _write(pd.DataFrame(tr), run, "transport_estimates")

        if producer_registry is not None and "block_id" in producer_registry.columns:
            s0 = inp.baseline_scenario()
            attach = {r["block_id"]: r["hub_id"] for r in sol["block_assignment"]
                      if r["scenario_id"] == s0}
            pr = producer_registry[["producer_id", "block_id"]].copy()
            pr["hub_id"] = pr["block_id"].map(attach)
            pr["scenario_id"] = s0
            out["producer_attachment"] = _write(pr, run, "producer_attachment")

    meta = {
        **report.get("kpis", {}),
        "solver": {k: report.get(k) for k in SOLVER_FIELDS},
        "math_check_expected": sol.get("math_check", {}).get("expected_total_tnd"),
        "fix_tnd_per_year": sol.get("math_check", {}).get("fix"),
        "variant_note": "strategic M1 estimate; not an executable M4/M5 route cost",
    }
    (run / "m1_report.json").write_text(json.dumps(meta, indent=2, default=str),
                                        encoding="utf-8")
    out["report"] = str(run / "m1_report.json")
    return out
