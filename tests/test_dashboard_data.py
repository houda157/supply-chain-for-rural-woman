from __future__ import annotations

import pandas as pd

from dashboard import data as d
from projetro.common.config import DataConfig
from projetro.m1.demo import make_demo_inputs as m1_demo
from projetro.m1.pipeline import run_m1
from projetro.m2.demo import make_demo_inputs as m2_demo
from projetro.m2.pipeline import run_m2


def test_dashboard_loads_m1_and_m2_demo(tmp_path):
    m1 = tmp_path / "m1"
    r1 = run_m1(m1_demo(), run_dir=m1)
    assert r1["solution"] is not None
    m2 = tmp_path / "m2"
    run_m2(m2_demo(), run_dir=m2)

    m1out = d.load_m1_run(m1)
    assert not m1out["hubs"].empty
    assert {"lon", "lat"} <= set(m1out["hubs"].columns)
    fig = d.build_map_figure(m1out, None)
    assert len(fig.data) >= 1
    assert d.build_cost_figure(m1out) is not None

    m2out = d.load_m2_run(m2)
    assert m2out is not None and not m2out["orders"].empty
    k = d.kpis(m1out, m2out)
    assert k["m2_service_rate"] > 0.99


def test_zone_choropleth_path(tmp_path):
    import geopandas as gpd
    from shapely.geometry import box

    gdf = gpd.GeoDataFrame(
        {"shapeID": ["A", "B"], "shapeName": ["left", "right"]},
        geometry=[box(0, 0, 1, 1), box(1, 0, 2, 1)], crs="EPSG:4326")
    gdf.to_file(tmp_path / "tunisia_adm2_geoboundaries.geojson", driver="GeoJSON")
    (tmp_path / "processed" / "m1").mkdir(parents=True)
    pd.DataFrame({"zone_id": ["Z_A", "Z_B"], "population": [10.0, 20.0]}).to_csv(
        tmp_path / "processed" / "m1" / "zone_population.csv", index=False)
    cfg = DataConfig(data_root=tmp_path, contracts_dir=tmp_path / "contracts",
                     processed_dir=tmp_path / "processed",
                     scenarios_dir=tmp_path / "scenarios")
    zones = d.load_zones(cfg)
    assert zones is not None
    assert len(zones["geojson"]["features"]) == 2
    empty = d.load_m1_run(tmp_path / "nope")
    fig = d.build_map_figure(empty, zones)
    assert any(str(tr.type).startswith("choropleth") for tr in fig.data)
