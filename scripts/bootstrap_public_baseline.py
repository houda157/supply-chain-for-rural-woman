"""Build the public-data baseline (ADM2 + WorldPop) for M1.

Usage:
  python scripts/bootstrap_public_baseline.py
  python scripts/bootstrap_public_baseline.py --raster <path> --out data/processed/m1
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from projetro.common.config import DataConfig  # noqa: E402
from projetro.preprocessing.public_baseline import compute_public_baseline  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--zones", default=None, help="ADM2 GeoJSON (default data_root)")
    ap.add_argument("--raster", default=None,
                    help="population raster (default processed female 15-64, else WorldPop total)")
    ap.add_argument("--out", default=None, help="output dir (default data/processed/m1)")
    ap.add_argument("--partial-block-context", action="store_true",
                    help="also write block_context.partial.csv with EMPTY distances")
    args = ap.parse_args(argv)

    cfg = DataConfig.from_env(project_root=Path(__file__).resolve().parents[1])
    try:
        report = compute_public_baseline(
            cfg, zones_path=args.zones, raster_path=args.raster, out_dir=args.out,
            write_partial_block_context=args.partial_block_context)
    except FileNotFoundError as exc:
        print(f"ERROR: missing public layer: {exc}", file=sys.stderr)
        return 2

    print(json.dumps({
        "official": report["official"],
        "raster": report["raster_used"]["kind"],
        "zones": report["zones"]["count"],
        "population_total": round(report["zones"]["population_total"], 3),
        "blocks_assigned": report["blocks"]["assigned"],
        "blocks_unmatched": report["blocks"]["unmatched"],
        "still_blocking": len(report["blocking_gaps"]),
    }, indent=2))
    print("\nRemaining [T]/derived gaps (compiler stays blocked):")
    for g in report["blocking_gaps"]:
        print(f"  - {g}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
