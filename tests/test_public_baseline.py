from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from projetro.common.config import DataConfig
from projetro.m1.compile_tables import _empty_cells
from projetro.preprocessing import public_baseline as pb


def _write_raster(path: Path) -> None:
    import rasterio
    from rasterio.transform import from_bounds

    arr = np.ones((10, 20), dtype="float32")
    arr[:, 10:] = 2.0
    transform = from_bounds(0.0, 0.0, 2.0, 1.0, 20, 10)
    with rasterio.open(path, "w", driver="GTiff", width=20, height=10, count=1,
                       dtype="float32", crs="EPSG:4326", transform=transform,
                       nodata=-99999.0) as dst:
        dst.write(arr, 1)


def _write_zones(path: Path) -> None:
    import geopandas as gpd
    from shapely.geometry import box

    gdf = gpd.GeoDataFrame(
        {"shapeID": ["A", "B"], "shapeName": ["left", "right"]},
        geometry=[box(0, 0, 1, 1), box(1, 0, 2, 1)], crs="EPSG:4326")
    gdf.to_file(path, driver="GeoJSON")


def test_zone_population_sums_pixels(tmp_path):
    zones_p, raster_p = tmp_path / "zones.geojson", tmp_path / "pop.tif"
    _write_zones(zones_p)
    _write_raster(raster_p)
    zones = pb.load_adm2_zones(zones_p)
    assert list(zones["zone_id"]) == ["Z_A", "Z_B"]

    out = pb.zone_population_from_raster(zones, raster_p)
    pop = dict(zip(out["zone_id"], out["population"]))
    assert pop["Z_A"] == pytest.approx(100.0)
    assert pop["Z_B"] == pytest.approx(200.0)


def test_blocks_join_to_zones_and_unmatched(tmp_path):
    zones_p = tmp_path / "zones.geojson"
    _write_zones(zones_p)
    zones = pb.load_adm2_zones(zones_p)
    blocks = pd.DataFrame({
        "block_id": ["B1", "B2", "B3"],
        "lon": [0.5, 1.5, 2.5],
        "lat": [0.5, 0.5, 0.5],
    })
    out = pb.assign_blocks_to_zones(blocks, zones)
    z = dict(zip(out["block_id"], out["zone_id"]))
    assert z["B1"] == "Z_A"
    assert z["B2"] == "Z_B"
    assert pd.isna(z["B3"])


def test_empty_cells_flags_nan():
    df = pd.DataFrame({"a": [1.0, np.nan], "b": [1, 2], "c": [None, None]})
    assert _empty_cells(df, ["a", "b"]) == ["a"]
    assert _empty_cells(df, ["b"]) == []


def test_compute_public_baseline_writes_tables_and_gaps(tmp_path):
    zones_p, raster_p = tmp_path / "zones.geojson", tmp_path / "pop.tif"
    _write_zones(zones_p)
    _write_raster(raster_p)
    proc = tmp_path / "processed"
    (proc / "grid").mkdir(parents=True)
    pd.DataFrame({
        "block_id": ["BLK_A", "BLK_B"],
        "left": [0.0, 1.8], "bottom": [0.0, 0.8],
        "right": [0.2, 2.0], "top": [0.2, 1.0],
        "width_deg": [0.2, 0.2], "depth": [0, 0],
        "female_15_64": [10.0, 20.0],
    }).to_csv(proc / "grid" / "adaptive_grid.csv", index=False)
    cfg = DataConfig(data_root=tmp_path, contracts_dir=tmp_path / "contracts",
                     processed_dir=proc, scenarios_dir=tmp_path / "scenarios")
    out = tmp_path / "m1"
    report = pb.compute_public_baseline(cfg, zones_path=zones_p, raster_path=raster_p,
                                        out_dir=out)

    assert report["official"] is False
    assert (out / "zone_population.csv").exists()
    assert (out / "block_zone.csv").exists()
    assert (out / "public_baseline_report.json").exists()
    assert not (out / "block_context.csv").exists()
    assert report["blocks"]["unmatched"] == 0
    assert report["zones"]["population_total"] == pytest.approx(300.0)
    assert report["blocking_gaps"]
