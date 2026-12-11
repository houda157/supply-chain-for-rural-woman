"""DEM slope computation for M1 E17 (real Copernicus GLO-30 tiles).

Slope is computed in percent (never degrees): dz/dx and dz/dy use metric
spacing derived from the pixel size and the tile latitude.
"""

from __future__ import annotations

import math
from pathlib import Path

import numpy as np
import rasterio
from rasterio.merge import merge

from projetro.preprocessing.pbf_extract import BBox


def _intersecting_tiles(dem_dir: str | Path, bbox: BBox) -> list[Path]:
    tiles = []
    for p in sorted(Path(dem_dir).glob("copernicus_glo30_*.tif")):
        with rasterio.open(p) as ds:
            b = ds.bounds
            if not (b.right < bbox.left or b.left > bbox.right
                    or b.top < bbox.bottom or b.bottom > bbox.top):
                tiles.append(p)
    if not tiles:
        raise FileNotFoundError(f"No DEM tiles intersect bbox {bbox} in {dem_dir}")
    return tiles


def slope_percent(dem: np.ndarray, res_x_deg: float, res_y_deg: float, lat: float) -> np.ndarray:
    """Return slope in percent from a DEM array (metres)."""
    dx_m = res_x_deg * 111_320.0 * math.cos(math.radians(lat))
    dy_m = res_y_deg * 110_540.0
    dz_dy, dz_dx = np.gradient(dem.astype("float64"), dy_m, dx_m)
    return np.sqrt(dz_dx**2 + dz_dy**2) * 100.0


def build_slope_for_bbox(dem_dir: str | Path, bbox: BBox, out_path: str | Path) -> dict:
    tiles = _intersecting_tiles(dem_dir, bbox)
    datasets = [rasterio.open(p) for p in tiles]
    try:
        arr, transform = merge(datasets, bounds=(bbox.left, bbox.bottom, bbox.right, bbox.top))
        profile = datasets[0].profile.copy()
        res_x, res_y = datasets[0].res
        nodata = datasets[0].nodata
    finally:
        for ds in datasets:
            ds.close()

    dem = arr[0].astype("float64")
    if nodata is not None:
        dem[dem == nodata] = np.nan
    lat_center = (bbox.bottom + bbox.top) / 2.0
    slope = slope_percent(dem, res_x, res_y, lat_center)
    slope = np.where(np.isfinite(slope), slope, np.nan)

    profile.update(dtype="float32", count=1, nodata=np.nan, compress="deflate",
                   height=slope.shape[0], width=slope.shape[1], transform=transform)
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with rasterio.open(out_path, "w", **profile) as dst:
        dst.write(slope.astype("float32"), 1)

    finite = slope[np.isfinite(slope)]
    return {
        "path": str(out_path),
        "tiles_used": [p.name for p in tiles],
        "shape": list(slope.shape),
        "slope_pct_p50": float(np.percentile(finite, 50)),
        "slope_pct_p90": float(np.percentile(finite, 90)),
        "slope_pct_max": float(finite.max()),
    }
