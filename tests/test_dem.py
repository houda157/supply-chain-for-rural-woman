import numpy as np
import pytest

from projetro.preprocessing.dem import slope_percent


def test_flat_plane_zero_slope():
    dem = np.full((10, 10), 100.0)
    s = slope_percent(dem, 0.001, 0.001, 36.0)
    assert np.nanmax(np.abs(s)) == pytest.approx(0.0, abs=1e-9)


def test_known_gradient():
    # 10% grade along x with 1 m pixel spacing approximation:
    res_x = 1.0 / (111_320.0 * np.cos(np.radians(0.0)))  # ~1 m at equator
    dem = np.tile(np.arange(10, dtype=float), (5, 1))  # +1 m per pixel in x
    s = slope_percent(dem, res_x, 0.001, 0.0)
    interior = s[1:-1, 1:-1]
    assert np.nanmedian(interior) == pytest.approx(100.0, rel=0.02)
