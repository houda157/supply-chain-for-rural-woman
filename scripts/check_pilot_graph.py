"""Quick verification of the pilot tile graph (E10 path attributes)."""

from __future__ import annotations

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from projetro.common.config import DataConfig  # noqa: E402
from projetro.preprocessing.path_cache import (  # noqa: E402
    load_graph, nearest_node, route_alternatives,
)


def main() -> int:
    cfg = DataConfig.from_env(PROJECT_ROOT)
    gp = cfg.processed_dir / "tiles" / "pilot_nw.graphml"
    G = load_graph(gp)
    print(f"[check] graph {G.number_of_nodes():,} nodes / {G.number_of_edges():,} edges")

    # two real coordinates inside the NW pilot bbox
    o = nearest_node(G, 8.60, 36.50)
    d = nearest_node(G, 9.00, 36.85)
    res = route_alternatives(G, o, d)
    for kind in ("distance_optimal", "time_optimal"):
        r = res[kind]
        print(f"[check] {kind}: {r['distance_km']:.2f} km, {r['travel_time_h']:.3f} h, "
              f"{len(r['path'])} nodes")
    print(f"[check] distance- and time-optimal paths identical: {res['paths_identical']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
