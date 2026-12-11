"""Gurobi helpers. Gurobi is the single solver for every LP/MILP in M1-M6.

Includes a size guard for the restricted (non-production) license, standardized
parameters, a solve report, and IIS dumping on infeasibility.
"""

from __future__ import annotations

import os
from pathlib import Path

try:
    import gurobipy as gp
    from gurobipy import GRB
    GUROBI_AVAILABLE = True
except Exception:  # pragma: no cover - import guard
    gp = None
    GRB = None
    GUROBI_AVAILABLE = False

RESTRICTED_MAX_VARS = 2000
RESTRICTED_MAX_CONSTRS = 2000


class LicenseCapacityError(RuntimeError):
    """Model exceeds the restricted Gurobi license limits."""


def gurobi_available() -> bool:
    return GUROBI_AVAILABLE


def _restricted_flag(restricted: bool | None) -> bool:
    if restricted is None:
        return os.environ.get("PROJETRO_GUROBI_RESTRICTED", "1") == "1"
    return restricted


def guard_model_size(num_vars: int, num_constrs: int, *, restricted: bool | None = None) -> None:
    """Raise if the model exceeds the restricted-license cap (default ON)."""
    if _restricted_flag(restricted):
        if num_vars > RESTRICTED_MAX_VARS or num_constrs > RESTRICTED_MAX_CONSTRS:
            raise LicenseCapacityError(
                f"model has {num_vars} vars / {num_constrs} constrs; restricted license "
                f"caps at {RESTRICTED_MAX_VARS}. Set PROJETRO_GUROBI_RESTRICTED=0 with a "
                f"full academic license to run real-size models.")


def configure_model(model, *, name: str = "projetro", mip_gap: float | None = None,
                    time_limit_s: float | None = None, threads: int | None = None,
                    log_path: str | Path | None = None, quiet: bool = False) -> None:
    model.ModelName = name
    if mip_gap is not None:
        model.Params.MIPGap = float(mip_gap)
    if time_limit_s is not None:
        model.Params.TimeLimit = float(time_limit_s)
    if threads is not None:
        model.Params.Threads = int(threads)
    if quiet:
        model.Params.OutputFlag = 0
    if log_path is not None:
        Path(log_path).parent.mkdir(parents=True, exist_ok=True)
        model.Params.LogFile = str(log_path)


def solve_and_report(model) -> dict:
    """Optimize and return a normalized status/objective/bound/gap report."""
    guard_model_size(model.NumVars, model.NumConstrs)
    model.optimize()
    report = {
        "status": int(model.Status),
        "status_name": _status_name(model.Status),
        "sol_count": int(model.SolCount),
        "obj": None,
        "bound": None,
        "mip_gap": None,
        "runtime_s": float(model.Runtime),
    }
    if model.SolCount > 0:
        report["obj"] = float(model.ObjVal)
        if model.IsMIP:
            report["bound"] = float(model.ObjBound)
            report["mip_gap"] = float(model.MIPGap)
    return report


def dump_iis(model, path: str | Path) -> Path:
    """Compute an IIS on an infeasible model and write it to ``path``."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    model.computeIIS()
    model.write(str(path))
    return path


def _status_name(status) -> str:
    if not GUROBI_AVAILABLE:
        return "GUROBI_UNAVAILABLE"
    names = {
        GRB.OPTIMAL: "OPTIMAL", GRB.INFEASIBLE: "INFEASIBLE",
        GRB.INF_OR_UNBD: "INF_OR_UNBD", GRB.UNBOUNDED: "UNBOUNDED",
        GRB.TIME_LIMIT: "TIME_LIMIT", GRB.INTERRUPTED: "INTERRUPTED",
    }
    return names.get(status, f"STATUS_{status}")
