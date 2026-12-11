import numpy as np
import rasterio
from rasterio.transform import from_origin

from projetro.preprocessing import adaptive_grid


def _make_raster(path, arr, west=9.0, north=37.0, res=0.01):
    h, w = arr.shape
    prof = dict(driver="GTiff", height=h, width=w, count=1, dtype="float32",
                crs="EPSG:4326", transform=from_origin(west, north, res, res))
    with rasterio.open(path, "w", **prof) as dst:
        dst.write(arr.astype("float32"), 1)


def test_adaptive_grid_subdivides_dense_area(tmp_path):
    arr = np.full((40, 40), 1.0)
    arr[:, :20] = 200.0  # dense left half
    p = tmp_path / "pop.tif"
    _make_raster(p, arr)
    cells = adaptive_grid.build_adaptive_grid(
        p, target=300.0, min_deg=0.02, max_deg=0.4)
    assert len(cells) > 4
    total = sum(c["female_15_64"] for c in cells)
    assert total == np.isclose(total, arr.sum(), rtol=1e-6) or abs(total - arr.sum()) < 1e-3
    widths = {round(c["width_deg"], 6) for c in cells}
    assert len(widths) > 1, "adaptive grid should produce several cell sizes"
    # smallest cells must sit in the dense (left) half
    smallest = min(cells, key=lambda c: c["width_deg"])
    assert smallest["left"] < 9.0 + 20 * 0.01


def test_empty_area_stays_coarse(tmp_path):
    arr = np.zeros((40, 40))
    p = tmp_path / "pop.tif"
    _make_raster(p, arr)
    cells = adaptive_grid.build_adaptive_grid(
        p, target=100.0, min_deg=0.02, max_deg=0.4)
    assert all(c["depth"] == 0 for c in cells)
