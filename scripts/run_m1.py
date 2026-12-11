"""Run M1. Today: the demo instance (works under the restricted license).

Real-data runs will use inputs prepared by the E1-E19 preprocessing once the [T]
team tables are present; this CLI will gain a --inputs path at that point.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from projetro.common.config import DataConfig  # noqa: E402
from projetro.m1.build_from_data import audit, build_from_data  # noqa: E402
from projetro.m1.demo import make_demo_inputs  # noqa: E402
from projetro.m1.pipeline import run_m1  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("--demo", action="store_true", help="solve the built-in test instance")
    src.add_argument("--from-data", action="store_true",
                     help="solve from data/processed/m1 canonical tables (real data only)")
    ap.add_argument("--variant", default="expected", choices=["expected", "worst", "cvar"])
    ap.add_argument("--run-dir", default=None)
    ap.add_argument("--quiet", action="store_true")
    ap.add_argument("--print-size", action="store_true")
    args = ap.parse_args()

    if args.demo:
        inp = make_demo_inputs()
    else:
        cfg = DataConfig.from_env(PROJECT_ROOT)
        readiness = audit(cfg)
        if not readiness.ready:
            print(json.dumps(readiness.to_dict(), indent=2))
            print("\nM1 real-data build is blocked (nothing was invented).", file=sys.stderr)
            return 2
        inp = build_from_data(cfg)
    if args.print_size:
        print("estimated model size:", inp.estimate_model_size())
    report = run_m1(inp, variant=args.variant, run_dir=args.run_dir, quiet=args.quiet)
    print(json.dumps({k: report.get(k) for k in
                      ("status_name", "obj", "bound", "mip_gap", "runtime_s")}, indent=2))
    if report.get("kpis"):
        print(json.dumps(report["kpis"], indent=2))
    if report.get("written"):
        print(json.dumps(report["written"], indent=2))
    return 0 if report.get("status_name") == "OPTIMAL" else 1


if __name__ == "__main__":
    raise SystemExit(main())
