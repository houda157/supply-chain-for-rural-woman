"""Audit M2 readiness (contracts + M1 outputs + params). Exit 2 if blocked."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from projetro.common.config import DataConfig  # noqa: E402
from projetro.m2.readiness import audit_m2  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--m1-run-dir", default="data/outputs/m1")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    cfg = DataConfig.from_env(project_root=Path(__file__).resolve().parents[1])
    r = audit_m2(cfg, run_dir=args.m1_run_dir)
    if args.json:
        print(json.dumps(r.to_dict(), indent=2))
    else:
        print("M2 READY" if r.ready else "M2 BLOCKED")
        for b in r.blockers:
            print(f"  - {b}")
    return 0 if r.ready else 2


if __name__ == "__main__":
    raise SystemExit(main())
