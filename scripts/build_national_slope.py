"""Phase 1 runner: national DEM slope (percent) for every built road-graph tile.

Resumable: skips tiles whose slope GeoTIFF already exists. Uses the real
Copernicus GLO-30 tiles from the configured data root.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from projetro.common.config import DataConfig  # noqa: E402
from projetro.preprocessing.dem import build_slope_for_bbox  # noqa: E402
from projetro.preprocessing.pbf_extract import BBox  # noqa: E402


def built_tiles(tile_dir: Path) -> list[tuple[str, list[float]]]:
    out = []
    for s in sorted(tile_dir.glob("*.summary.json")):
        try:
            d = json.loads(s.read_text(encoding="utf-8"))
        except Exception:
            continue
        if "bbox" in d and d.get("is_directed") is not None:
            name = s.name.replace(".summary.json", "")
            out.append((name, d["bbox"]))
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--max-tiles", type=int, default=0, help="0 = no cap")
    args = ap.parse_args()

    cfg = DataConfig.from_env(PROJECT_ROOT)
    tile_dir = cfg.processed_dir / "tiles"
    tiles = built_tiles(tile_dir)
    print(f"[slope] {len(tiles)} built tile(s) to cover")

    summary_path = tile_dir / "national_slope_summary.json"
    results = json.loads(summary_path.read_text(encoding="utf-8")) if summary_path.exists() else {}
    done = 0
    for name, bb in tiles:
        out = tile_dir / f"{name}.slope_pct.tif"
        if out.exists():
            continue
        if args.max_tiles and done >= args.max_tiles:
            print(f"[slope] reached --max-tiles {args.max_tiles}, stopping.")
            break
        t0 = time.time()
        try:
            info = build_slope_for_bbox(cfg.data_root, BBox(*bb), out)
            info["seconds"] = round(time.time() - t0, 1)
            results[name] = info
            done += 1
            print(f"[slope] {name}: p50={info['slope_pct_p50']:.1f}% "
                  f"p90={info['slope_pct_p90']:.1f}% in {info['seconds']}s")
        except Exception as exc:
            results[name] = {"error": repr(exc)}
            print(f"[slope] {name}: FAILED {exc!r}")
        summary_path.write_text(json.dumps(results, indent=2), encoding="utf-8")

    print(f"[slope] done this run: {done} tile(s); summary -> {summary_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
