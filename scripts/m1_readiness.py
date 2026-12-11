"""Audit whether real M1 canonical tables are present; write a readiness report."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from projetro.common.config import DataConfig  # noqa: E402
from projetro.m1.build_from_data import write_readiness  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=None)
    args = ap.parse_args()
    cfg = DataConfig.from_env(PROJECT_ROOT)
    r = write_readiness(cfg, args.out)
    print(json.dumps(r.to_dict(), indent=2))
    return 0 if r.ready else 2


if __name__ == "__main__":
    raise SystemExit(main())
