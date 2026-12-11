from __future__ import annotations

import numpy as np
import geopandas as gpd
import pytest
from shapely.geometry import Point, box

from projetro.preprocessing.osm_public import compute_context, nearest_distance_km


def test_nearest_distance_projected():
    pts = gpd.GeoDataFrame(geometry=[Point(0, 0), Point(10, 0)], crs=32632)
    feat = gpd.GeoDataFrame(geometry=[box(0, 0, 0, 10)], crs=32632)
    d = nearest_distance_km(pts, feat)
    assert d[0] == pytest.approx(0.0)
    assert d[1] == pytest.approx(0.01)


def test_nearest_distance_empty_is_inf():
    pts = gpd.GeoDataFrame(geometry=[Point(0, 0)], crs=32632)
    empty = gpd.GeoDataFrame(geometry=[], crs=32632)
    d = nearest_distance_km(pts, empty)
    assert np.isinf(d[0])


def test_compute_context_joins_zone_and_distances():
    zones = gpd.GeoDataFrame(
        {"zone_id": ["Z_A"], "zone_name": ["zone"]},
        geometry=[box(0, 0, 2, 2)], crs=4326)
    pts = gpd.GeoDataFrame(
        {"block_id": ["B1"], "lon": [1.0], "lat": [1.0]},
        geometry=[Point(1.0, 1.0)], crs=4326)
    forest = gpd.GeoDataFrame(geometry=[box(1.02, 0.98, 1.04, 1.02)], crs=4326).to_crs(32632)
    post = gpd.GeoDataFrame(geometry=[Point(1.1, 1.1)], crs=4326).to_crs(32632)
    water = gpd.GeoDataFrame(geometry=[], crs=32632)
    ctx = compute_context(pts, zones, {"forest": forest, "post_offices": post,
                                       "waterways": water})
    row = ctx.iloc[0]
    assert row["zone_id"] == "Z_A"
    assert 0.0 < row["dist_to_forest_km"] < 5.0
    assert row["dist_to_post_km"] > 0.0
    assert np.isinf(row["dist_to_oued_m"])
