"""WorldPop female 15-64 aggregation for M1 E1 (real 100 m age-sex data)."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import rasterio


def list_female_age_files(raw_dir: str | Path) -> list[Path]:
    files = sorted(Path(raw_dir).glob("tun_f_*_2024_CN_100m_*.tif"))
    if not files:
        raise FileNotFoundError(
            f"No WorldPop female age files in {raw_dir}. Expected tun_f_15..60_*.tif")
    return files


def sum_female_15_64(files: list[Path], *, expected_count: int = 10):
    """Sum the female age bands into one array (reads one band at a time)."""
    if len(files) != expected_count:
        raise ValueError(
            f"expected {expected_count} female 15-64 bands, got {len(files)}")
    with rasterio.open(files[0]) as ds0:
        profile = ds0.profile.copy()
        ref = (ds0.shape, ds0.transform, ds0.crs)
        acc = np.zeros(ds0.shape, dtype="float64")
    for p in files:
        with rasterio.open(p) as ds:
            if (ds.shape, ds.transform, ds.crs) != ref:
                raise ValueError(f"raster {p.name} is not aligned with the reference")
            acc += ds.read(1, masked=True).filled(0.0).astype("float64")
    profile.update(dtype="float32", count=1, compress="deflate")
    return acc.astype("float32"), profile


def write_female_15_64(raw_dir: str | Path, out_path: str | Path) -> dict:
    files = list_female_age_files(raw_dir)
    arr, profile = sum_female_15_64(files)
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with rasterio.open(out_path, "w", **profile) as dst:
        dst.write(arr, 1)
    return {
        "total_female_15_64": float(arr.sum()),
        "shape": list(arr.shape),
        "n_bands": len(files),
        "path": str(out_path),
    }
