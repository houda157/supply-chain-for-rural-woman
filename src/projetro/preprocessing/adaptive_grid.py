"""Density-adaptive E1 grid (quadtree over real WorldPop female 15-64).

The quadtree runs in *pixel space* over a summed-area table, so every raster
cell is counted exactly once (no boundary loss). Cells shrink where women are
dense (more than ``target`` women) and stay coarse where they are sparse.
"""

from __future__ import annotations

import csv
import json
import math
from pathlib import Path

import numpy as np
import rasterio
from rasterio.windows import from_bounds


def _summed_area(arr: np.ndarray) -> np.ndarray:
    s = np.zeros((arr.shape[0] + 1, arr.shape[1] + 1), dtype="float64")
    s[1:, 1:] = arr.cumsum(0).cumsum(1)
    return s


def _bbox_pop(s: np.ndarray, r0: int, c0: int, r1: int, c1: int) -> float:
    return float(s[r1, c1] - s[r0, c1] - s[r1, c0] + s[r0, c0])


def build_adaptive_grid(raster_path: str | Path, *, target: float = 500.0,
                        min_deg: float = 0.002245, max_deg: float = 0.0898,
                        bbox: tuple[float, float, float, float] | None = None,
                        max_depth: int = 12) -> list[dict]:
    with rasterio.open(raster_path) as ds:
        transform = ds.transform
        a, b, c, d, e, f = transform.a, transform.b, transform.c, transform.d, transform.e, transform.f
        if abs(b) > 1e-12 or abs(d) > 1e-12:
            raise ValueError("adaptive grid expects a north-up raster (no rotation)")
        arr = ds.read(1).astype("float64")
        arr = np.where(np.isfinite(arr), arr, 0.0)
        r0, r1, c0, c1 = 0, ds.height, 0, ds.width
        if bbox is not None:
            left, bottom, right, top = bbox
            win = from_bounds(left, bottom, right, top, transform)
            c0 = max(0, int(math.floor(win.col_off)))
            c1 = min(ds.width, int(math.ceil(win.col_off + win.width)))
            r0 = max(0, int(math.floor(win.row_off)))
            r1 = min(ds.height, int(math.ceil(win.row_off + win.height)))
        sub = arr[r0:r1, c0:c1]
        s = _summed_area(sub)
        H, W = sub.shape
        res_x, res_y = abs(a), abs(e)
        max_px = max(1, int(round(max_deg / res_x)))
        min_px = max(1, int(round(min_deg / res_x)))

        stack = []
        for rr in range(0, H, max_px):
            for cc in range(0, W, max_px):
                stack.append((rr, cc, min(rr + max_px, H), min(cc + max_px, W), 0))

        cells = []
        while stack:
            rr0, cc0, rr1, cc1, depth = stack.pop()
            pop = _bbox_pop(s, rr0, cc0, rr1, cc1)
            wpx, hpx = cc1 - cc0, rr1 - rr0
            can_split = (pop > target and wpx >= 2 * min_px and hpx >= 2 * min_px
                         and depth < max_depth)
            if can_split:
                mr, mc = (rr0 + rr1) // 2, (cc0 + cc1) // 2
                stack.extend([
                    (rr0, cc0, mr, mc, depth + 1),
                    (rr0, mc, mr, cc1, depth + 1),
                    (mr, cc0, rr1, mc, depth + 1),
                    (mr, mc, rr1, cc1, depth + 1),
                ])
                continue
            left = c + a * (c0 + cc0)
            right = c + a * (c0 + cc1)
            top = f + e * (r0 + rr0)
            bottom = f + e * (r0 + rr1)
            cells.append({"left": left, "bottom": bottom, "right": right, "top": top,
                          "width_deg": right - left, "depth": depth,
                          "female_15_64": pop})

    cells.sort(key=lambda x: (round(x["bottom"], 9), round(x["left"], 9)))
    for idx, cell in enumerate(cells):
        cell["block_id"] = f"BLK_{idx:06d}"
    return cells


def summarize(cells: list[dict]) -> dict:
    pops = np.array([c["female_15_64"] for c in cells], dtype="float64")
    widths = np.array([c["width_deg"] for c in cells], dtype="float64")
    return {
        "n_cells": len(cells),
        "total_female_15_64": float(pops.sum()),
        "pop_p50": float(np.percentile(pops, 50)),
        "pop_p90": float(np.percentile(pops, 90)),
        "pop_max": float(pops.max()) if len(pops) else 0.0,
        "width_deg_min": float(widths.min()) if len(widths) else 0.0,
        "width_deg_max": float(widths.max()) if len(widths) else 0.0,
        "n_distinct_widths": int(len(set(np.round(widths, 9)))),
        "n_empty_cells": int((pops <= 0).sum()),
    }


def write_cells(cells: list[dict], geojson_path: str | Path, csv_path: str | Path) -> None:
    geojson_path, csv_path = Path(geojson_path), Path(csv_path)
    geojson_path.parent.mkdir(parents=True, exist_ok=True)
    features = []
    for c in cells:
        l, bt, r, t = c["left"], c["bottom"], c["right"], c["top"]
        features.append({
            "type": "Feature",
            "properties": {"block_id": c["block_id"],
                           "female_15_64": round(c["female_15_64"], 3),
                           "width_deg": round(c["width_deg"], 9),
                           "depth": c["depth"]},
            "geometry": {"type": "Polygon",
                         "coordinates": [[[l, bt], [r, bt], [r, t], [l, t], [l, bt]]]},
        })
    geojson_path.write_text(json.dumps(
        {"type": "FeatureCollection", "features": features}), encoding="utf-8")

    with csv_path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["block_id", "left", "bottom", "right", "top",
                    "width_deg", "depth", "female_15_64"])
        for c in cells:
            w.writerow([c["block_id"], c["left"], c["bottom"], c["right"], c["top"],
                        c["width_deg"], c["depth"], round(c["female_15_64"], 4)])
