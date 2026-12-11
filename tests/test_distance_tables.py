import networkx as nx
import pandas as pd
import pytest

from projetro.preprocessing.distance_tables import block_points, build_distance_tables, zone_points


def _graph():
    G = nx.MultiDiGraph()
    G.graph["crs"] = "epsg:4326"
    G.add_node(1, x=8.0, y=36.0)
    G.add_node(2, x=8.1, y=36.0)
    G.add_node(3, x=8.2, y=36.0)
    for u, v, length in [(1, 2, 1000.0), (2, 1, 1000.0),
                         (2, 3, 2000.0), (3, 2, 2000.0)]:
        G.add_edge(u, v, length=length, travel_time=length / 10.0)
    return G


def test_block_points_and_zone_centroid():
    grid = pd.DataFrame({"block_id": ["B1", "B2"], "left": [8.0, 8.1],
                         "bottom": [36.0, 36.0], "right": [8.1, 8.2],
                         "top": [36.1, 36.1]})
    ctx = pd.DataFrame({"block_id": ["B1", "B2"], "zone_id": ["Z1", "Z1"]})
    blocks = block_points(grid, ctx)
    assert blocks["lon"].tolist() == pytest.approx([8.05, 8.15])
    zones = zone_points(blocks)
    assert len(zones) == 1
    assert zones.iloc[0]["lon"] == pytest.approx(8.10)


def test_distance_tables_directed_values():
    G = _graph()
    blocks = pd.DataFrame({"block_id": ["B2", "B3"], "lon": [8.1, 8.2],
                           "lat": [36.0, 36.0], "area_deg2": [0.01, 0.01],
                           "zone_id": ["Z1", "Z1"]})
    zones = pd.DataFrame({"zone_id": ["Z1"], "lon": [8.1], "lat": [36.0]})
    hubs = pd.DataFrame({"hub_id": ["H1"], "lon": [8.0], "lat": [36.0]})
    bdf, zdf = build_distance_tables(G, blocks, hubs, zones)
    b = bdf.set_index("block_id")
    assert b.loc["B2", "distance_km"] == pytest.approx(1.0)
    assert b.loc["B2", "time_h"] == pytest.approx(100.0 / 3600.0)
    assert b.loc["B3", "distance_km"] == pytest.approx(3.0)
    assert bool(b.loc["B2", "road_available"])
    assert zdf.iloc[0]["distance_km"] == pytest.approx(1.0)
    assert bool(zdf.iloc[0]["road_available"])


def test_empty_hubs_rejected():
    with pytest.raises(ValueError):
        build_distance_tables(_graph(), pd.DataFrame({"block_id": [], "lon": [], "lat": []}),
                              pd.DataFrame(columns=["hub_id", "lon", "lat"]))
