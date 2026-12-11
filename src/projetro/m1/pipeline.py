"""M1 pipeline: solve a prepared instance and write canonical hand-off tables."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from projetro.m1.inputs import M1Inputs
from projetro.m1.model import solve_m1

SOLVER_FIELDS = ("status_name", "obj", "bound", "mip_gap", "runtime_s", "sol_count")


def run_m1(inp: M1Inputs, *, variant: str = "expected", run_dir: str | Path | None = None,
           **solve_kwargs) -> dict:
    report = solve_m1(inp, variant=variant, **solve_kwargs)
    if run_dir is not None and report.get("solution") is not None:
        report["written"] = write_m1_outputs(report, run_dir)
    return report


def write_m1_outputs(report: dict, run_dir: str | Path) -> dict:
    run = Path(run_dir)
    run.mkdir(parents=True, exist_ok=True)
    sol = report["solution"]
    out = {}
    for name in ("hubs_open", "block_assignment", "zone_assignment", "flows"):
        p = run / f"{name}.csv"
        pd.DataFrame(sol[name]).to_csv(p, index=False)
        out[name] = str(p)
    meta = {**report.get("kpis", {}),
            "solver": {k: report.get(k) for k in SOLVER_FIELDS},
            "variant_note": "strategic M1 estimate; not an executable M4/M5 route cost"}
    (run / "m1_report.json").write_text(json.dumps(meta, indent=2, default=str), encoding="utf-8")
    out["report"] = str(run / "m1_report.json")
    return out
