"""Phase 1 runner: build + persist the real Tunisia directed drive graph.

Usage:
    python scripts/build_road_graph.py
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from projetro.common.config import DataConfig  # noqa: E402
from projetro.preprocessing.road_graph import (  # noqa: E402
    build_drive_graph, save_graph, write_summary,
)


def main() -> int:
    cfg = DataConfig.from_env(PROJECT_ROOT)
    pbf = cfg.data_root / "tunisia-260925.osm.pbf"
    print(f"[phase1] OSM PBF: {pbf} ({pbf.exists()})")
    t0 = time.time()
    G = build_drive_graph(pbf)
    print(f"[phase1] graph built in {time.time() - t0:.1f}s: "
          f"{G.number_of_nodes():,} nodes, {G.number_of_edges():,} edges")

    out = cfg.processed_dir / "road_graph_tn.graphml"
    save_graph(G, out)
    write_summary(G, cfg.processed_dir / "road_graph_summary.json")
    print(f"[phase1] saved: {out}")
    print(f"[phase1] summary: {cfg.processed_dir / 'road_graph_summary.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
