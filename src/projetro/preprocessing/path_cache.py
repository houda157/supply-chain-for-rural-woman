"""Pairwise path attributes and cache (maths reference E10, §7.2).

Distance-optimal and time-optimal paths may differ on a directed road graph.
Never report the distance of one path with the time of another. This module
computes, for each path, ALL of its own attributes on the same physical path.
"""

from __future__ import annotations

from pathlib import Path

import networkx as nx
import osmnx as ox

from projetro.common.units import s_to_h


def load_graph(graphml_path: str | Path) -> nx.MultiDiGraph:
    return ox.load_graphml(Path(graphml_path))


def nearest_node(G: nx.MultiDiGraph, lon: float, lat: float):
    return ox.distance.nearest_nodes(G, lon, lat)


def _edge_attr(G, u, v, weight: str) -> float:
    data = G.get_edge_data(u, v)
    if not data:
        raise nx.NetworkXNoPath(f"no edge {u}->{v}")
    vals = [d[weight] for d in data.values() if weight in d]
    if not vals:
        raise KeyError(f"edge {u}->{v} has no {weight!r}")
    return float(min(vals))


def path_attributes(G: nx.MultiDiGraph, path) -> dict:
    """Sum a single physical path's own length and travel time."""
    length_m = 0.0
    time_s = 0.0
    for u, v in zip(path[:-1], path[1:]):
        length_m += _edge_attr(G, u, v, "length")
        time_s += _edge_attr(G, u, v, "travel_time")
    return {"length_m": length_m, "travel_time_s": time_s,
            "distance_km": length_m / 1000.0, "travel_time_h": s_to_h(time_s)}


def route_alternatives(G: nx.MultiDiGraph, orig, dest) -> dict:
    """Return distance-optimal and time-optimal paths, each with both attrs."""
    p_dist = nx.shortest_path(G, orig, dest, weight="length")
    p_time = nx.shortest_path(G, orig, dest, weight="travel_time")
    return {
        "distance_optimal": {"path": p_dist, **path_attributes(G, p_dist)},
        "time_optimal": {"path": p_time, **path_attributes(G, p_time)},
        "paths_identical": p_dist == p_time,
    }
