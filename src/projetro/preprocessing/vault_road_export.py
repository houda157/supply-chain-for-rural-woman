"""R2 road export: directed road graph -> vault matrices / reseau / chemins.

The vault operational chain reads three R2-owned artefacts (Catalogue des
fichiers): ``matrices.csv`` (pairwise km/minutes/climb/accessible per vehicle
class), ``reseau.graphml`` (undirected graph used by M5's bridge/valley
filter, nodes carrying ``x``/``y``) and ``chemins.json`` (selected paths).
Until now the demo used fixture haversine distances; this module computes
them on the real directed OSMnx-style graph built by
``preprocessing.road_graph`` (``length`` metres, ``travel_time`` seconds,
``highway`` class), keeping maths §7.2: distance-optimal and time-optimal
paths may differ, and every reported pair uses the **time-optimal** path's
own length/time/climb consistently (maths §10 #4). Vehicle admissibility:
``camionnette`` excludes track-class edges, ``4x4`` may use them.
"""

from __future__ import annotations

import json
import math
from pathlib import Path

import networkx as nx
import pandas as pd

TRACK_CLASSES = {"track", "path", "footway", "cycleway", "bridleway",
                 "steps", "construction", "corridor", "crossing"}
VEHICLES = ("camionnette", "4x4")
MATRIX_COLS = ["from_id", "to_id", "type_vehicule", "km", "minutes",
               "montee_m", "descente_m", "accessible"]


def _f(v, default: float = 0.0) -> float:
    try:
        return float(v)
    except (TypeError, ValueError):
        return default


def load_graph(path: str | Path) -> nx.Graph:
    """Load a directed GraphML road graph, coercing numeric attributes."""
    G = nx.read_graphml(str(path))
    for _, d in G.nodes(data=True):
        d["x"] = _f(d.get("x"))
        d["y"] = _f(d.get("y"))
    edges = G.edges(keys=True, data=True) if G.is_multigraph() else G.edges(data=True)
    for e in edges:
        d = e[-1]
        d["length"] = _f(d.get("length"))
        tt = _f(d.get("travel_time"))
        if tt <= 0:
            speed = _f(d.get("speed_kph"))
            tt = d["length"] / (speed * 1000.0 / 3600.0) if speed > 0 else d["length"] / 8.0
        d["travel_time"] = tt
    return G


def _iter_edges(G):
    if G.is_multigraph():
        yield from G.edges(keys=True, data=True)
    else:
        for u, v, d in G.edges(data=True):
            yield u, v, None, d


def snap_points(points: pd.DataFrame, G: nx.Graph,
                max_snap_m: float = 5000.0) -> tuple[dict, list, dict]:
    """Snap each point to its graph node (exact id first, else nearest)."""
    coords = [(str(n), _f(d.get("y")), _f(d.get("x")))
              for n, d in G.nodes(data=True) if d.get("x") is not None]
    snap: dict[str, str] = {}
    dists: dict[str, float] = {}
    unsnapped: list[str] = []
    for r in points.itertuples(index=False):
        d = r._asdict()
        pid, lat, lon = str(d["point_id"]), float(d["lat"]), float(d["lon"])
        if pid in G:
            snap[pid], dists[pid] = pid, 0.0
            continue
        best, best_m = None, math.inf
        coslat = math.cos(math.radians(lat))
        for nid, nlat, nlon in coords:
            m = math.hypot((nlat - lat) * 110540.0, (nlon - lon) * 111320.0 * coslat)
            if m < best_m:
                best, best_m = nid, m
        if best is not None and best_m <= max_snap_m:
            snap[pid], dists[pid] = best, best_m
        else:
            unsnapped.append(pid)
    return snap, unsnapped, dists


def _vehicle_graph(G: nx.Graph, vehicle: str) -> nx.DiGraph:
    H = nx.DiGraph()
    for u, v, _k, d in _iter_edges(G):
        if vehicle == "camionnette" and str(d.get("highway", "")) in TRACK_CLASSES:
            continue
        length = _f(d.get("length"))
        if length <= 0:
            continue
        H.add_edge(str(u), str(v), length=length,
                   travel_time=_f(d.get("travel_time"), length / 8.0),
                   highway=str(d.get("highway", "")))
    return H


def _edge_attr(H: nx.DiGraph, u: str, v: str, key: str) -> float:
    data = H[u][v]
    if "length" not in data and data:  # multigraph-style dict of keys
        data = min(data.values(), key=lambda dd: dd.get("length", math.inf))
    return _f(data.get(key))


def export_road_layer(points_csv: str | Path, graph_path: str | Path,
                      out_dir: str | Path, *, max_snap_m: float = 5000.0,
                      buffer_deg: float = 0.1) -> dict:
    """Compute vault matrices/reseau/chemins for ``points_csv`` on ``graph_path``."""
    points = pd.read_csv(points_csv)
    need = {"point_id", "lat", "lon"}
    if need - set(points.columns):
        raise ValueError(f"points.csv missing columns {sorted(need - set(points.columns))}")
    G = load_graph(graph_path)
    snap, unsnapped, dists = snap_points(points, G, max_snap_m)
    if not snap:
        raise ValueError("no point could be snapped to the road graph")

    node_lat = {str(n): _f(d.get("y")) for n, d in G.nodes(data=True)}
    node_lon = {str(n): _f(d.get("x")) for n, d in G.nodes(data=True)}
    # Elevation (m) only when the graph carries it; latitude is NOT elevation.
    # Without elevation data climb/drop stay 0 (slope term effectively off,
    # consistent with activer_charge_pente=0 in the demo parametres).
    node_elev = {str(n): _f(d.get("elevation")) for n, d in G.nodes(data=True)}
    rows: list[dict] = []
    chemins: list[dict] = []  # UI format: {from_id,to_id,type_vehicule,coords[[lat,lon]]}
    reachable = {v: 0 for v in VEHICLES}
    total_pairs = 0
    for vehicle in VEHICLES:
        H = _vehicle_graph(G, vehicle)
        for src_pt, src_node in snap.items():
            paths = nx.single_source_dijkstra_path(H, src_node, weight="travel_time")
            for dst_pt, dst_node in snap.items():
                if dst_pt == src_pt:
                    continue
                total_pairs += 1
                base = {"from_id": src_pt, "to_id": dst_pt, "type_vehicule": vehicle}
                path = paths.get(dst_node)
                if not path:
                    rows.append({**base, "km": 0.0, "minutes": 0.0, "montee_m": 0.0,
                                 "descente_m": 0.0, "accessible": 0})
                    continue
                reachable[vehicle] += 1
                km = sum(_edge_attr(H, path[i], path[i + 1], "length")
                         for i in range(len(path) - 1)) / 1000.0
                minutes = sum(_edge_attr(H, path[i], path[i + 1], "travel_time")
                              for i in range(len(path) - 1)) / 60.0
                climb = drop = 0.0
                for i in range(len(path) - 1):
                    delev = (node_elev.get(str(path[i + 1]), 0.0)
                             - node_elev.get(str(path[i]), 0.0))
                    climb += max(0.0, delev)
                    drop += max(0.0, -delev)
                rows.append({**base, "km": round(km, 3), "minutes": round(minutes, 2),
                             "montee_m": round(climb, 1), "descente_m": round(drop, 1),
                             "accessible": 1})
                chemins.append({
                    "from_id": src_pt, "to_id": dst_pt, "type_vehicule": vehicle,
                    "coords": [[node_lat.get(str(n), 0.0), node_lon.get(str(n), 0.0)]
                               for n in path]})

    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(rows, columns=MATRIX_COLS).to_csv(out / "matrices.csv", index=False)
    (out / "chemins.json").write_text(
        json.dumps(chemins, ensure_ascii=False), encoding="utf-8")

    # Undirected reseau for M5 valley/bridge filter: snapped bbox + buffer.
    lats = [node_lat[n] for n in snap.values()]
    lons = [_f(G.nodes[n].get("x")) if n in G else 0.0 for n in snap.values()]
    lat0, lat1 = min(lats) - buffer_deg, max(lats) + buffer_deg
    lon0, lon1 = min(lons) - buffer_deg, max(lons) + buffer_deg
    U = nx.Graph()
    for n, d in G.nodes(data=True):
        if lat0 <= _f(d.get("y")) <= lat1 and lon0 <= _f(d.get("x")) <= lon1:
            U.add_node(str(n), x=_f(d.get("x")), y=_f(d.get("y")))
    for u, v, _k, d in _iter_edges(G):
        if str(u) in U and str(v) in U and _f(d.get("length")) > 0:
            U.add_edge(str(u), str(v), length=_f(d.get("length")),
                       travel_time=_f(d.get("travel_time")),
                       highway=str(d.get("highway", "")))
    nx.write_graphml(U, str(out / "reseau.graphml"))

    report = {
        "graph": str(graph_path), "points": len(points),
        "snapped": {k: {"node": v, "snap_m": round(dists[k], 1)} for k, v in snap.items()},
        "unsnapped": unsnapped,
        "pairs_per_vehicle": total_pairs // len(VEHICLES),
        "reachable": reachable,
        "reseau_nodes": U.number_of_nodes(), "reseau_edges": U.number_of_edges(),
    }
    (out / "road_export_report.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    return report
