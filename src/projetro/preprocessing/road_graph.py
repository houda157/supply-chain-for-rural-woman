"""Directed OSM road graph construction (maths reference §7.1, E10).

Builds a directed drivable graph from the real Tunisia OSM PBF extract, adds
speed and travel-time edge attributes, and persists it for M1/M4/M5.
"""

from __future__ import annotations

import json
from pathlib import Path

import networkx as nx
import osmnx as ox

# OSM highway-type fallback speeds (km/h) used when a rural tile has no maxspeed
# tags at all; documented in docs/DATA_SOURCES_AND_FORMATS.md.
HWY_SPEEDS = {
    "motorway": 100, "motorway_link": 45,
    "trunk": 85, "trunk_link": 40,
    "primary": 65, "primary_link": 30,
    "secondary": 55, "secondary_link": 25,
    "tertiary": 40, "tertiary_link": 20,
    "unclassified": 25, "residential": 25,
    "living_street": 10, "service": 15,
}
FALLBACK_SPEED_KPH = 30


def build_drive_graph(pbf_path: str | Path, *, network_type: str = "drive",
                      retain_all: bool = True) -> nx.MultiDiGraph:
    """Load the real PBF into a directed MultDiGraph with speeds + travel times.

    retain_all=True keeps every weak component (not just the largest) so that
    adjacent tiles sharing an overlap buffer stitch together at the borders.
    """
    pbf_path = Path(pbf_path)
    if not pbf_path.exists():
        raise FileNotFoundError(f"Missing real OSM PBF: {pbf_path}")
    ox.settings.log_console = True
    ox.settings.use_cache = True
    G = ox.graph.graph_from_pbf(pbf_path, network_type=network_type,
                                retain_all=retain_all)
    G = ox.add_edge_speeds(G, hwy_speeds=HWY_SPEEDS, fallback=FALLBACK_SPEED_KPH)
    G = ox.add_edge_travel_times(G)
    return G


def save_graph(G: nx.MultiDiGraph, out_path: str | Path) -> Path:
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    ox.save_graphml(G, out_path)
    return out_path


def graph_summary(G: nx.MultiDiGraph) -> dict:
    return {
        "nodes": G.number_of_nodes(),
        "edges": G.number_of_edges(),
        "is_directed": G.is_directed(),
        "is_multigraph": G.is_multigraph(),
        "self_loops": nx.number_of_selfloops(G),
        "weakly_connected_components": nx.number_weakly_connected_components(G),
    }


def write_summary(G: nx.MultiDiGraph, out_path: str | Path) -> Path:
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(graph_summary(G), indent=2), encoding="utf-8")
    return out_path
