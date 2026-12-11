"""Smoke test the merged national graph and a cross-tile route."""

from __future__ import annotations

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from projetro.common.config import DataConfig  # noqa: E402
from projetro.preprocessing.national_graph import (  # noqa: E402
    cross_tile_route, graph_stats, load_national_graph,
)


def main() -> int:
    cfg = DataConfig.from_env(PROJECT_ROOT)
    G = load_national_graph(cfg.processed_dir / "tiles")
    st = graph_stats(G)
    print(f"[national] {st['nodes']:,} nodes / {st['edges']:,} edges; "
          f"components={st['components']} largest={st['largest_component']:,} "
          f"second={st['second_component']:,}")
    # real cross-tile pair: Jendouba area -> Tunis area (spans several tiles)
    res = cross_tile_route(G, 8.75, 36.50, 10.18, 36.80)
    for k in ("distance_optimal", "time_optimal"):
        r = res[k]
        print(f"[national] {k}: {r['distance_km']:.2f} km, {r['travel_time_h']:.3f} h, "
              f"{len(r['path'])} nodes")
    print(f"[national] paths identical: {res['paths_identical']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
