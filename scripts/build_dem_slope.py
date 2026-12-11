"""Phase 1 runner: DEM slope (percent) for a bbox using real Copernicus tiles."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from projetro.common.config import DataConfig  # noqa: E402
from projetro.preprocessing.dem import build_slope_for_bbox  # noqa: E402
from projetro.preprocessing.pbf_extract import BBox  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--name", required=True)
    ap.add_argument("--left", type=float, required=True)
    ap.add_argument("--bottom", type=float, required=True)
    ap.add_argument("--right", type=float, required=True)
    ap.add_argument("--top", type=float, required=True)
    args = ap.parse_args()

    cfg = DataConfig.from_env(PROJECT_ROOT)
    bbox = BBox(args.left, args.bottom, args.right, args.top)
    out = cfg.processed_dir / "tiles" / f"{args.name}.slope_pct.tif"
    info = build_slope_for_bbox(cfg.data_root, bbox, out)
    (cfg.processed_dir / "tiles" / f"{args.name}.slope_summary.json").write_text(
        json.dumps(info, indent=2), encoding="utf-8")
    print(f"[dem] tiles={info['tiles_used']}")
    print(f"[dem] slope p50={info['slope_pct_p50']:.1f}% p90={info['slope_pct_p90']:.1f}% "
          f"max={info['slope_pct_max']:.1f}%")
    print(f"[dem] wrote {info['path']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
