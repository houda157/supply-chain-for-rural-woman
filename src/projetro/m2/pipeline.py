"""M2 pipeline: solve and write §4.5 outputs."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from projetro.m2.inputs import M2Inputs
from projetro.m2.model import solve_m2

SOLVER_FIELDS = ("status_name", "obj", "bound", "mip_gap", "runtime_s", "sol_count")


def _write(df: pd.DataFrame, run: Path, name: str) -> str:
    p = run / f"{name}.csv"
    df.to_csv(p, index=False)
    return str(p)


def run_m2(inp: M2Inputs, *, run_dir: str | Path | None = None, **solve_kwargs) -> dict:
    report = solve_m2(inp, **solve_kwargs)
    if run_dir is not None and report.get("solution") is not None:
        report["written"] = write_m2_outputs(report, run_dir)
    return report


def write_m2_outputs(report: dict, run_dir: str | Path) -> dict:
    run = Path(run_dir)
    run.mkdir(parents=True, exist_ok=True)
    sol = report["solution"]
    out = {}
    for name in ("allocations", "order_summary", "fairness_rates",
                 "producer_revenue", "to_m4"):
        out[name] = _write(pd.DataFrame(sol.get(name, [])), run, name)

    meta = {
        **report.get("kpis", {}),
        "method": report.get("method"),
        "cost_tnd": report.get("cost_tnd"),
        "stage1_obj": report.get("stage1_obj"),
        "stage2_obj": report.get("stage2_obj"),
        "math_check": report.get("math_check"),
        "warnings": report.get("warnings", []),
        "solver": {k: report.get(k) for k in SOLVER_FIELDS},
        "note": "M2 is a pure LP; producer revenue is a KPI, not an objective term "
                "unless chi_buy=1.",
    }
    (run / "m2_report.json").write_text(json.dumps(meta, indent=2, default=str),
                                        encoding="utf-8")
    out["report"] = str(run / "m2_report.json")
    return out
