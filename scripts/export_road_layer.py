"""Export vault road layer (matrices.csv, reseau.graphml, chemins.json) from a
directed tile GraphML and a points.csv. See projetro.preprocessing.vault_road_export.

  python scripts/export_road_layer.py --points data/synthetic_tunisia_2026/points.csv \
      --graph data/processed/tiles/tile_1_5.graphml --out data/road_export_demo
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from projetro.preprocessing.vault_road_export import export_road_layer  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--points", required=True)
    ap.add_argument("--graph", required=True, help="tile GraphML (directed, length/travel_time/highway)")
    ap.add_argument("--out", required=True)
    ap.add_argument("--max-snap-m", type=float, default=5000.0)
    ap.add_argument("--buffer-deg", type=float, default=0.1)
    a = ap.parse_args()
    report = export_road_layer(a.points, a.graph, a.out,
                               max_snap_m=a.max_snap_m, buffer_deg=a.buffer_deg)
    print(json.dumps({k: report[k] for k in
                      ("pairs_per_vehicle", "reachable", "unsnapped",
                       "reseau_nodes", "reseau_edges")}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
