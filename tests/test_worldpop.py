import numpy as np
import pytest
import rasterio
from rasterio.transform import from_origin

from projetro.preprocessing import worldpop


def _write_tif(path, arr):
    profile = dict(driver="GTiff", height=arr.shape[0], width=arr.shape[1], count=1,
                   dtype="float32", crs="EPSG:4326",
                   transform=from_origin(9.0, 37.0, 0.001, 0.001))
    with rasterio.open(path, "w", **profile) as dst:
        dst.write(arr.astype("float32"), 1)


def test_sum_female_15_64(tmp_path):
    files = []
    for i in range(10):
        p = tmp_path / f"tun_f_{i:02d}_2024_CN_100m_R2025A_v1.tif"
        _write_tif(p, np.full((4, 5), float(i + 1)))
        files.append(p)
    arr, profile = worldpop.sum_female_15_64(files)
    assert arr.shape == (4, 5)
    assert float(arr.sum()) == pytest.approx(55.0 * 20)  # sum(1..10)=55 per cell * 20 cells
    assert profile["dtype"] == "float32"


def test_wrong_band_count_raises(tmp_path):
    p = tmp_path / "tun_f_15_2024_CN_100m_R2025A_v1.tif"
    _write_tif(p, np.zeros((2, 2)))
    with pytest.raises(ValueError):
        worldpop.sum_female_15_64([p])
