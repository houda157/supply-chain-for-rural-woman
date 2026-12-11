"""Phase 1 runner: density-adaptive E1 grid from real WorldPop female 15-64."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from projetro.preprocessing.adaptive_grid import (  # noqa: E402
    build_adaptive_grid, summarize, write_cells,
)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--target", type=float, default=500.0,
                    help="target women per cell")
    ap.add_argument("--min-m", type=float, default=250.0, help="minimum cell edge (m)")
    ap.add_argument("--max-m", type=float, default=10_000.0, help="maximum cell edge (m)")
    args = ap.parse_args()

    raster = PROJECT_ROOT / "data" / "processed" / "worldpop_female_15_64_100m.tif"
    if not raster.exists():
        raise FileNotFoundError(f"run scripts/build_worldpop_e1.py first: {raster}")
    min_deg = args.min_m / 111_320.0
    max_deg = args.max_m / 111_320.0
    cells = build_adaptive_grid(raster, target=args.target,
                                min_deg=min_deg, max_deg=max_deg)
    out_dir = PROJECT_ROOT / "data" / "processed" / "grid"
    write_cells(cells, out_dir / "adaptive_grid.geojson", out_dir / "adaptive_grid.csv")
    info = {**summarize(cells), "target": args.target,
            "min_m": args.min_m, "max_m": args.max_m}
    (out_dir / "adaptive_grid_summary.json").write_text(
        json.dumps(info, indent=2), encoding="utf-8")
    print(json.dumps(info, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
