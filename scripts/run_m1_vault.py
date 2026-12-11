"""Run M1 on the vault CSV contract: read <data-dir>, solve, write the M1 outputs there.

Usage: python scripts/run_m1_vault.py --data-dir data
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from projetro.m1.vault_io import run_M1  # noqa: E402

REPORT_FIELDS = ("status_name", "variant", "obj", "bound", "mip_gap", "runtime_s", "sol_count")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--data-dir", default="data", help="folder with the vault CSV files")
    ap.add_argument("--verbose", action="store_true", help="show the Gurobi log")
    args = ap.parse_args()

    rep = run_M1(args.data_dir, quiet=not args.verbose)
    summary = {k: rep.get(k) for k in REPORT_FIELDS}
    summary["recomputed_objective"] = rep["solution"]["expected_total_tnd"]
    summary["hubs_open"] = [(h["hub_id"], h["build_option"]) for h in rep["solution"]["hubs_open"]]
    summary["written"] = rep["written"]
    summary["notes"] = rep["notes"]
    print(json.dumps(summary, indent=2, ensure_ascii=False, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
