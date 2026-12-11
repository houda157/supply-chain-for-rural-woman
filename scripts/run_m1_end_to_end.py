"""One-command M1 end to end: (compile) -> readiness -> build -> solve -> outputs.

With a full academic Gurobi license and real [T] data:
    set PROJETRO_GUROBI_RESTRICTED=0
    python scripts/run_m1_end_to_end.py --from-data --run-dir data/outputs/m1

Use --demo for the fixture (works under the restricted license).
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from projetro.common.config import DataConfig  # noqa: E402
from projetro.m1.build_from_data import audit, build_from_data, write_readiness  # noqa: E402
from projetro.m1.compile_tables import CompileBlocked, compile_m1_tables  # noqa: E402
from projetro.m1.demo import make_demo_inputs  # noqa: E402
from projetro.m1.pipeline import run_m1  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("--demo", action="store_true")
    src.add_argument("--from-data", action="store_true")
    ap.add_argument("--skip-compile", action="store_true")
    ap.add_argument("--variant", default="expected", choices=["expected", "worst", "cvar"])
    ap.add_argument("--run-dir", default=str(PROJECT_ROOT / "data" / "outputs" / "m1"))
    ap.add_argument("--mip-gap", type=float, default=None)
    ap.add_argument("--time-limit", type=float, default=None)
    ap.add_argument("--threads", type=int, default=None)
    ap.add_argument("--quiet", action="store_true")
    args = ap.parse_args()

    cfg = DataConfig.from_env(PROJECT_ROOT)

    if args.demo:
        inp = make_demo_inputs()
        registry = None
    else:
        if not args.skip_compile:
            try:
                res = compile_m1_tables(cfg)
                print(json.dumps({"compiled": res.stats, "warnings": res.warnings},
                                 indent=2))
            except CompileBlocked as exc:
                print(json.dumps({"compile_blockers": exc.blockers}, indent=2))
                print("Cannot compile E1-E19 inputs yet (nothing invented).", file=sys.stderr)
                return 2
        ready = write_readiness(cfg)
        if not ready.ready:
            print(json.dumps(ready.to_dict(), indent=2))
            print("M1 inputs not ready.", file=sys.stderr)
            return 2
        inp = build_from_data(cfg)
        reg = Path(cfg.contracts_dir) / "producer_registry.csv"
        registry = None
        if reg.exists():
            import pandas as pd
            registry = pd.read_csv(reg)

    report = run_m1(inp, variant=args.variant, run_dir=args.run_dir,
                    producer_registry=registry, quiet=args.quiet,
                    mip_gap=args.mip_gap, time_limit_s=args.time_limit,
                    threads=args.threads)
    print(json.dumps({k: report.get(k) for k in
                      ("status_name", "obj", "bound", "mip_gap", "runtime_s")}, indent=2))
    print(json.dumps(report.get("written", {}), indent=2))
    return 0 if report.get("status_name") == "OPTIMAL" else 1


if __name__ == "__main__":
    raise SystemExit(main())
