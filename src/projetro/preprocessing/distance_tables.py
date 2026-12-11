"""E10 distance tables: directed road-graph shortest paths for M1 assignments.

Produces the two canonical tables consumed by the M1 compiler:

* ``block_hub_distances.csv``  block_id, hub_id, distance_km, time_h, road_available
* ``zone_hub_distances.csv``   zone_id,  hub_id, distance_km, time_h, road_available

Collection (block -> hub) and delivery (hub -> zone) are evaluated on the
*correct direction* of the directed graph: collection uses the reversed graph
(source = hub, target = block), delivery uses the forward graph. Per
[NORM] Path-purpose rule, distance and time are each read from their own
shortest-path tree (``length`` and ``travel_time``), never mixed across paths.
"""

from __future__ import annotations

import math
from pathlib import Path

import networkx as nx
import numpy as np
import osmnx as ox
import pandas as pd

from projetro.common.units import s_to_h


def block_points(grid: pd.DataFrame, ctx: pd.DataFrame | None = None) -> pd.DataFrame:
    """Block centroids from the adaptive grid; attach zone_id when available."""
    out = pd.DataFrame({
        "block_id": grid["block_id"],
        "lon": (grid["left"] + grid["right"]) / 2.0,
        "lat": (grid["bottom"] + grid["top"]) / 2.0,
        "area_deg2": (grid["right"] - grid["left"]) * (grid["top"] - grid["bottom"]),
    })
    if ctx is not None and "zone_id" in ctx.columns:
        out = out.merge(ctx[["block_id", "zone_id"]], on="block_id", how="left")
    else:
        out["zone_id"] = None
    return out


def zone_points(blocks: pd.DataFrame) -> pd.DataFrame:
    """Area-weighted zone centroids from their blocks (derived, reproducible)."""
    b = blocks.dropna(subset=["zone_id"]).copy()
    if b.empty:
        return pd.DataFrame(columns=["zone_id", "lon", "lat"])
    b["w"] = b["area_deg2"].clip(lower=1e-12)
    b["wx"] = b["w"] * b["lon"]
    b["wy"] = b["w"] * b["lat"]
    g = b.groupby("zone_id")[["w", "wx", "wy"]].sum()
    g["lon"] = g["wx"] / g["w"]
    g["lat"] = g["wy"] / g["w"]
    return g.reset_index()[["zone_id", "lon", "lat"]]


def _one(d: dict, node) -> tuple[float, float, bool]:
    if node in d:
        v = d[node]
        if isinstance(v, tuple):
            return float(v[0]), float(v[1]), True
        return float(v), float(v), True
    return (math.nan, math.nan, False)


def build_distance_tables(G: nx.MultiDiGraph, blocks: pd.DataFrame, hubs: pd.DataFrame,
                          zones: pd.DataFrame | None = None, *,
                          length_weight: str = "length",
                          time_weight: str = "travel_time",
                          progress=None) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Return (block_hub_distances, zone_hub_distances) for all reachable pairs."""
    if hubs.empty:
        raise ValueError("no hubs supplied to E10 distance builder")
    b_nodes = ox.distance.nearest_nodes(G, X=blocks["lon"].to_numpy(),
                                        Y=blocks["lat"].to_numpy())
    b_nodes = np.atleast_1d(b_nodes)
    z_nodes = []
    if zones is not None and not zones.empty:
        z_nodes = np.atleast_1d(ox.distance.nearest_nodes(
            G, X=zones["lon"].to_numpy(), Y=zones["lat"].to_numpy()))

    G_rev = G.reverse(copy=False)
    brow, zrow = [], []
    for i, hrow in enumerate(hubs.itertuples(index=False)):
        src = ox.distance.nearest_nodes(G, X=float(hrow.lon), Y=float(hrow.lat))
        # hub -> node (delivery direction)
        f_len = nx.single_source_dijkstra_path_length(G, src, weight=length_weight)
        f_tim = nx.single_source_dijkstra_path_length(G, src, weight=time_weight)
        # node -> hub (collection direction)
        r_len = nx.single_source_dijkstra_path_length(G_rev, src, weight=length_weight)
        r_tim = nx.single_source_dijkstra_path_length(G_rev, src, weight=time_weight)
        for b, node in zip(blocks["block_id"], b_nodes):
            m, _t, ok = _one(r_len, node)
            if ok:
                km = m / 1000.0
                t = r_tim.get(node, math.nan)
                t = float(s_to_h(t)) if not math.isnan(t) else math.nan
            else:
                km, t = math.nan, math.nan
            brow.append({"block_id": b, "hub_id": hrow.hub_id, "distance_km": km,
                         "time_h": t, "road_available": bool(ok)})
        if zones is not None and not zones.empty:
            for z, node in zip(zones["zone_id"], z_nodes):
                m, _t, ok = _one(f_len, node)
                if ok:
                    km = m / 1000.0
                    t = f_tim.get(node, math.nan)
                    t = float(s_to_h(t)) if not math.isnan(t) else math.nan
                else:
                    km, t = math.nan, math.nan
                zrow.append({"zone_id": z, "hub_id": hrow.hub_id, "distance_km": km,
                             "time_h": t, "road_available": bool(ok)})
        if progress:
            progress(i + 1, len(hubs), hrow.hub_id)

    bdf = pd.DataFrame(brow, columns=["block_id", "hub_id", "distance_km", "time_h",
                                      "road_available"])
    zdf = pd.DataFrame(zrow, columns=["zone_id", "hub_id", "distance_km", "time_h",
                                      "road_available"])
    return bdf, zdf


def write_distance_tables(out_dir: str | Path, bdf: pd.DataFrame, zdf: pd.DataFrame,
                          summary: dict) -> dict:
    import json
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    bp = out / "block_hub_distances.csv"
    zp = out / "zone_hub_distances.csv"
    bdf.to_csv(bp, index=False)
    zdf.to_csv(zp, index=False)
    sp = out / "distance_summary.json"
    sp.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return {"block_hub": str(bp), "zone_hub": str(zp), "summary": str(sp)}
