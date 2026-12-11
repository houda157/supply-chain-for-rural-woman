"""Compile the canonical M1 tables from real contracts + derived tables (E1-E19)."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from projetro.common.config import DataConfig  # noqa: E402
from projetro.m1.compile_tables import CompileBlocked, compile_m1_tables  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=None, help="default: <project>/data/processed/m1")
    args = ap.parse_args()
    cfg = DataConfig.from_env(PROJECT_ROOT)
    out = args.out or (Path(cfg.processed_dir) / "m1")
    try:
        res = compile_m1_tables(cfg, out_dir=out)
    except CompileBlocked as exc:
        print(json.dumps({"blockers": exc.blockers}, indent=2))
        return 2
    print(json.dumps({"stats": res.stats, "warnings": res.warnings}, indent=2))
    print(f"wrote canonical M1 tables to {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
