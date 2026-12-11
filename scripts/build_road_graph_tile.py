"""Phase 1 runner: build a memory-bounded tiled road graph from the real PBF.

Examples:
    # one pilot tile (NW, validation)
    python scripts/build_road_graph_tile.py --name pilot_nw --left 8.4 --bottom 36.2 --right 9.2 --top 37.0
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
from projetro.preprocessing.pbf_extract import BBox, extract_bbox_pbf  # noqa: E402
from projetro.preprocessing.road_graph import (  # noqa: E402
    build_drive_graph, save_graph, graph_summary,
)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--name", required=True)
    ap.add_argument("--left", type=float, required=True)
    ap.add_argument("--bottom", type=float, required=True)
    ap.add_argument("--right", type=float, required=True)
    ap.add_argument("--top", type=float, required=True)
    args = ap.parse_args()

    cfg = DataConfig.from_env(PROJECT_ROOT)
    pbf = cfg.data_root / "tunisia-260925.osm.pbf"
    bbox = BBox(args.left, args.bottom, args.right, args.top)
    tile_dir = cfg.processed_dir / "tiles"
    tile_pbf = tile_dir / f"{args.name}.osm.pbf"

    print(f"[tile:{args.name}] extracting bbox {bbox} from {pbf.name}")
    t0 = time.time()
    counts = extract_bbox_pbf(pbf, tile_pbf, bbox)
    print(f"[tile:{args.name}] extract {time.time()-t0:.1f}s nodes={counts['nodes']:,} "
          f"ways={counts['ways']:,} pbf={counts['pbf_bytes']/1e6:.1f}MB")

    t1 = time.time()
    G = build_drive_graph(tile_pbf)
    print(f"[tile:{args.name}] graph {time.time()-t1:.1f}s "
          f"{G.number_of_nodes():,} nodes {G.number_of_edges():,} edges")

    out = tile_dir / f"{args.name}.graphml"
    save_graph(G, out)
    summary = graph_summary(G)
    summary["bbox"] = (bbox.left, bbox.bottom, bbox.right, bbox.top)
    summary["extract_counts"] = counts
    (tile_dir / f"{args.name}.summary.json").write_text(
        json.dumps(summary, indent=2), encoding="utf-8")
    print(f"[tile:{args.name}] saved {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
