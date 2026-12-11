"""Scénario 09 : tous les lieux du Sahel sont sur la terre ferme."""
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scenarios"))
import data_regions as R  # noqa: E402


def test_terre_et_mer():
    assert R.on_land(36.81, 10.15) and R.on_land(35.678, 10.096)  # Tunis, Kairouan
    assert not R.on_land(36.25, 10.60) and not R.on_land(35.95, 10.85)  # golfe de Hammamet, large de Sousse


def test_point_en_mer_ramene_a_terre():
    lat, lon = R.clamp_on_land(36.25, 10.60)
    assert lat == 36.25 and lon < 10.60 and R.on_land(lat, lon)


def test_scenario_sahel_a_terre(tmp_path):
    R.build_sousse(tmp_path)
    p = pd.read_csv(tmp_path / "points.csv")
    assert [r.point_id for r in p.itertuples() if not R.on_land(r.lat, r.lon)] == []
