"""Phase 1 runner: resumable country-wide tiled road-graph builder.

Skips tiles whose summary JSON already exists, so it can be run in batches.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
import time
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from projetro.common.config import DataConfig  # noqa: E402
from projetro.preprocessing.pbf_extract import BBox, extract_bbox_pbf  # noqa: E402
from projetro.preprocessing.road_graph import (  # noqa: E402
    build_drive_graph, save_graph, graph_summary,
)

TUNISIA = BBox(left=7.49, bottom=30.23, right=11.60, top=37.55)


def make_grid(bbox: BBox, tile_deg: float):
    nlon = math.ceil((bbox.right - bbox.left) / tile_deg)
    nlat = math.ceil((bbox.top - bbox.bottom) / tile_deg)
    for i in range(nlon):
        for j in range(nlat):
            left = bbox.left + i * tile_deg
            bottom = bbox.bottom + j * tile_deg
            right = min(left + tile_deg, bbox.right)
            top = min(bottom + tile_deg, bbox.top)
            yield f"tile_{i}_{j}", BBox(left, bottom, right, top)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tile", type=float, default=1.0)
    ap.add_argument("--max-tiles", type=int, default=0, help="0 = no cap")
    ap.add_argument("--keep-pbf", action="store_true",
                    help="keep intermediate .osm.pbf tiles (default: delete after build)")
    ap.add_argument("--buffer", type=float, default=0.05,
                    help="degrees of overlap added to each extraction bbox (default 0.05)")
    ap.add_argument("--force", action="store_true",
                    help="rebuild tiles even if a summary/graph already exists")
    ap.add_argument("--left", type=float, default=TUNISIA.left)
    ap.add_argument("--bottom", type=float, default=TUNISIA.bottom)
    ap.add_argument("--right", type=float, default=TUNISIA.right)
    ap.add_argument("--top", type=float, default=TUNISIA.top)
    args = ap.parse_args()

    cfg = DataConfig.from_env(PROJECT_ROOT)
    pbf = cfg.data_root / "tunisia-260925.osm.pbf"
    tile_dir = cfg.processed_dir / "tiles"
    tile_dir.mkdir(parents=True, exist_ok=True)
    grid_bbox = BBox(args.left, args.bottom, args.right, args.top)

    tiles = list(make_grid(grid_bbox, args.tile))
    print(f"[grid] {len(tiles)} tiles of {args.tile} deg over {grid_bbox}")

    done = 0
    for name, bbox in tiles:
        summary_path = tile_dir / f"{name}.summary.json"
        graph_path = tile_dir / f"{name}.graphml"
        if not args.force and summary_path.exists():
            if graph_path.exists():
                continue
            try:
                if json.loads(summary_path.read_text(encoding="utf-8")).get("skip"):
                    continue
            except Exception:
                pass
        if args.max_tiles and done >= args.max_tiles:
            print(f"[grid] reached --max-tiles {args.max_tiles}, stopping.")
            break
        t0 = time.time()
        try:
            tile_pbf = tile_dir / f"{name}.osm.pbf"
            b = max(0.0, args.buffer)
            eb = BBox(bbox.left - b, bbox.bottom - b, bbox.right + b, bbox.top + b)
            counts = extract_bbox_pbf(pbf, tile_pbf, eb)
            if counts["ways"] < 10:
                summary_path.write_text(json.dumps(
                    {"skip": True, "bbox": (bbox.left, bbox.bottom, bbox.right, bbox.top),
                     "buffer_deg": b, **counts}), encoding="utf-8")
                print(f"[grid] {name}: near-empty, skipped")
                if not args.keep_pbf:
                    tile_pbf.unlink(missing_ok=True)
                continue
            G = build_drive_graph(tile_pbf)
            save_graph(G, graph_path)
            if not args.keep_pbf:
                tile_pbf.unlink(missing_ok=True)
            summary = {**graph_summary(G), "bbox": (bbox.left, bbox.bottom, bbox.right, bbox.top),
                       "buffer_deg": b,
                       "extract_bbox": (eb.left, eb.bottom, eb.right, eb.top),
                       "extract_counts": counts, "seconds": round(time.time() - t0, 1)}
            summary_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
            done += 1
            print(f"[grid] {name}: {summary['nodes']:,}n {summary['edges']:,}e "
                  f"in {summary['seconds']}s")
        except Exception as exc:  # keep going, record failure
            print(f"[grid] {name}: FAILED {exc!r}")
            summary_path.write_text(json.dumps({"error": repr(exc)}), encoding="utf-8")

    print(f"[grid] done this run: {done} tile(s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
