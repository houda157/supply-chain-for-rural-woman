"""Merge per-tile road graphs into one national graph for cross-tile routing.

Why merging works: osmnx keeps the original OSM node IDs, which are global.
A border node that survives simplification in two adjacent tiles has the same
node ID in both, so ``nx.compose`` stitches them automatically. Gaps can occur
where one tile simplified a border node away; ``stitch_components`` can bridge
those with short connector edges (clearly flagged ``connector=True``).
"""

from __future__ import annotations

from pathlib import Path

import networkx as nx
import osmnx as ox

from projetro.preprocessing.path_cache import nearest_node, route_alternatives


def load_national_graph(tile_dir: str | Path, pattern: str = "tile_*.graphml",
                        limit: int = 0) -> nx.MultiDiGraph:
    files = sorted(Path(tile_dir).glob(pattern))
    if limit:
        files = files[:limit]
    if not files:
        raise FileNotFoundError(f"no tile graphs matching {pattern} in {tile_dir}")
    graphs = [ox.load_graphml(p) for p in files]
    return nx.compose_all(graphs)


def graph_stats(G: nx.MultiDiGraph) -> dict:
    comps = sorted((len(c) for c in nx.weakly_connected_components(G)), reverse=True)
    return {
        "nodes": G.number_of_nodes(),
        "edges": G.number_of_edges(),
        "components": len(comps),
        "largest_component": comps[0] if comps else 0,
        "second_component": comps[1] if len(comps) > 1 else 0,
    }


def _xy_m(G, n):
    lat, lon = G.nodes[n]["y"], G.nodes[n]["x"]
    return lon * 111_320.0, lat * 110_540.0


def stitch_components(G: nx.MultiDiGraph, max_gap_m: float = 200.0,
                      max_edges: int = 5_000) -> int:
    """Bridge the largest component to nearby nodes in other components."""
    comps = sorted(nx.weakly_connected_components(G), key=len, reverse=True)
    if len(comps) <= 1:
        return 0
    main = comps[0]
    added = 0
    for comp in comps[1:]:
        if len(comp) < 20:
            continue
        best = None
        for n in comp:
            x, y = _xy_m(G, n)
            for m in main:
                mx, my = _xy_m(G, m)
                d = ((x - mx) ** 2 + (y - my) ** 2) ** 0.5
                if best is None or d < best[0]:
                    best = (d, n, m)
        if best and best[0] <= max_gap_m:
            d, a, b = best
            G.add_edge(a, b, length=d, travel_time=d / (30_000.0 / 3600.0),
                       connector=True, highway="connector")
            main = main | comp
            added += 1
            if added >= max_edges:
                break
    return added


def cross_tile_route(G: nx.MultiDiGraph, o_lon: float, o_lat: float,
                     d_lon: float, d_lat: float) -> dict:
    o = nearest_node(G, o_lon, o_lat)
    d = nearest_node(G, d_lon, d_lat)
    return route_alternatives(G, o, d)


if __name__ == "__main__":  # pragma: no cover - manual smoke
    import sys
    root = Path(__file__).resolve().parents[3]
    g = load_national_graph(root / "data" / "processed" / "tiles")
    print(graph_stats(g))
