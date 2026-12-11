"""Run M2 (grouped-order allocation LP).

  python scripts/run_m2.py --demo
  python scripts/run_m2.py --from-data --m1-run-dir data/outputs/m1 ^
      --run-dir data/outputs/m2
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from projetro.common.config import DataConfig  # noqa: E402
from projetro.m2.demo import make_demo_inputs  # noqa: E402
from projetro.m2.pipeline import run_m2  # noqa: E402
from projetro.m2.readiness import build_m2_inputs  # noqa: E402


def _summary(report: dict) -> dict:
    sol = report.get("solution") or {}
    return {
        "status": report.get("status_name"),
        "method": report.get("method"),
        "cost_tnd": round(float(report.get("cost_tnd") or 0.0), 4),
        "stage2_obj": report.get("stage2_obj"),
        "kpis": sol.get("kpis"),
        "written": report.get("written"),
        "warnings": report.get("warnings", []),
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--demo", action="store_true")
    ap.add_argument("--from-data", action="store_true")
    ap.add_argument("--m1-run-dir", default="data/outputs/m1")
    ap.add_argument("--run-dir", default=None)
    ap.add_argument("--mode", choices=["lexicographic", "weighted"], default=None)
    args = ap.parse_args(argv)
    if not (args.demo or args.from_data):
        ap.error("choose --demo or --from-data")

    cfg = DataConfig.from_env(project_root=Path(__file__).resolve().parents[1])
    if args.demo:
        inp = make_demo_inputs()
        run_dir = Path(args.run_dir) if args.run_dir else Path("data/outputs/m2_demo")
    else:
        try:
            inp = build_m2_inputs(cfg, run_dir=args.m1_run_dir)
        except ValueError as exc:
            print(str(exc), file=sys.stderr)
            return 2
        run_dir = Path(args.run_dir) if args.run_dir else Path("data/outputs/m2")

    report = run_m2(inp, run_dir=run_dir, mode=args.mode)
    print(json.dumps(_summary(report), indent=2, default=str))
    return 0 if report.get("solution") is not None else 3


if __name__ == "__main__":
    raise SystemExit(main())
