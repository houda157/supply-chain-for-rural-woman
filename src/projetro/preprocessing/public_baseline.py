"""Public-data baseline: derive what is legitimately public, never guess the rest.

Fills only fields backed by downloaded public layers:
  * ADM2 (delegation) zones  -> GeoBoundaries ``tunisia_adm2_geoboundaries.geojson`` [K]
  * zone population          -> WorldPop 100 m raster aggregated by ADM2 [K]
  * block -> zone            -> spatial join of E1 grid centroids [K, derived]

It deliberately does **not** write ``block_context.csv``: ``dist_to_forest_km``
and ``dist_to_post_km`` have no public source in the local pack, and filling
them with a placeholder would silently zero E1 eligibility. They are reported
as gaps so the strict compiler keeps blocking. Same for every ``[T]`` contract.
"""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

ADM2_FILENAME = "tunisia_adm2_geoboundaries.geojson"
TOTAL_POP_FILENAME = "tun_pop_2024_CN_100m_R2025A_v1.tif"
FEMALE_RASTER_NAME = "worldpop_female_15_64_100m.tif"

PUBLIC_SOURCES = {
    "adm2": {
        "file": ADM2_FILENAME,
        "url": "https://www.geoboundaries.org/",
        "license": "CC BY 4.0 (geoBoundaries ADM2, TUN)",
        "provenance_tag": "[K]",
    },
    "worldpop_total_2024": {
        "file": TOTAL_POP_FILENAME,
        "url": "https://hub.worldpop.org/",
        "license": "CC BY 4.0 (WorldPop 2024, 100 m, constrained)",
        "provenance_tag": "[K]",
    },
    "worldpop_female_15_64": {
        "file": FEMALE_RASTER_NAME,
        "url": "https://hub.worldpop.org/",
        "license": "CC BY 4.0 (WorldPop 2024, 100 m, constrained)",
        "provenance_tag": "[K]",
        "note": "derived in-repo from WorldPop age/sex rasters; target population for E8",
    },
}

GAPS = [
    "block_context.dist_to_forest_km: needs a forest/land-cover layer (DGF map or ESA WorldCover)",
    "block_context.dist_to_post_km: needs La Poste office locations",
    "candidate_sites.*: needs real candidate hub coordinates + E17 site attributes",
    "producer_registry / offers: primary [T] data, not published",
    "harvest_zone_params (species area, rotation, accessible share): [T] provincial data",
    "seasonal_profile, scenario_probabilities, penetration_profile: [T] design choices",
    "buyer_contract_demand, transport_quotes, cost params: [T] negotiated/contract data",
]


def _first_col(df: pd.DataFrame, candidates: tuple[str, ...], what: str) -> str:
    for c in candidates:
        if c in df.columns:
            return c
    raise ValueError(f"{what}: none of {candidates} in columns {list(df.columns)}")


def load_adm2_zones(path: str | Path):
    """Return GeoDataFrame with ``zone_id``/``zone_name``/``geometry`` (EPSG:4326)."""
    import geopandas as gpd

    gdf = gpd.read_file(path)
    if gdf.crs is None:
        gdf = gdf.set_crs(4326)
    gdf = gdf.to_crs(4326)
    id_col = _first_col(gdf, ("shapeID", "shapeId", "shape_id", "id"), "ADM2 id")
    name_col = _first_col(gdf, ("shapeName", "shape_name", "name"), "ADM2 name")
    zones = gdf[[id_col, name_col, "geometry"]].rename(
        columns={id_col: "zone_id", name_col: "zone_name"})
    zones["zone_id"] = "Z_" + zones["zone_id"].astype(str)
    return zones.reset_index(drop=True)


def zone_population_from_raster(zones, raster_path: str | Path, *,
                                column: str = "population") -> pd.DataFrame:
    """Sum raster pixels inside each polygon (nodata and negatives -> 0)."""
    import numpy as np
    import rasterio
    from rasterio.mask import mask

    rows = []
    with rasterio.open(raster_path) as src:
        if src.crs is not None and src.crs.to_epsg() not in (None, 4326):
            zones = zones.to_crs(src.crs)
        for _, z in zones.iterrows():
            geom = z.geometry.__geo_interface__
            try:
                data, _ = mask(src, [geom], crop=True, filled=True, all_touched=False)
            except ValueError:
                pop = 0.0
            else:
                arr = np.asarray(data, dtype="float64")
                if src.nodata is not None:
                    arr[arr == src.nodata] = 0.0
                arr[~np.isfinite(arr)] = 0.0
                arr[arr < 0] = 0.0
                pop = float(arr.sum())
            rows.append({"zone_id": z["zone_id"], column: pop})
    return pd.DataFrame(rows)


def assign_blocks_to_zones(blocks: pd.DataFrame, zones, *,
                           lon: str = "lon", lat: str = "lat") -> pd.DataFrame:
    """Spatial join of block centroids to ADM2 polygons (first match wins)."""
    import geopandas as gpd

    pts = gpd.GeoDataFrame(
        blocks[["block_id"]].copy(),
        geometry=gpd.points_from_xy(blocks[lon], blocks[lat]),
        crs=4326,
    )
    joined = gpd.sjoin(pts, zones[["zone_id", "geometry"]], how="left",
                       predicate="intersects")
    joined = joined.drop_duplicates("block_id", keep="first")
    return joined[["block_id", "zone_id"]].reset_index(drop=True)


def _resolve_raster(cfg, explicit: str | Path | None) -> tuple[Path, str]:
    if explicit is not None:
        p = Path(explicit)
        if not p.exists():
            raise FileNotFoundError(p)
        return p, "explicit"
    female = Path(cfg.processed_dir) / FEMALE_RASTER_NAME
    if female.exists():
        return female, "worldpop_female_15_64"
    total = Path(cfg.data_root) / TOTAL_POP_FILENAME
    if not total.exists():
        raise FileNotFoundError(f"no population raster: {female} or {total}")
    return total, "worldpop_total_2024"


def compute_public_baseline(cfg, *, zones_path: str | Path | None = None,
                            raster_path: str | Path | None = None,
                            out_dir: str | Path | None = None,
                            write_partial_block_context: bool = False) -> dict:
    """Write ``zone_population.csv`` + ``block_zone.csv`` and a gap report."""
    zones_path = Path(zones_path) if zones_path else Path(cfg.data_root) / ADM2_FILENAME
    if not zones_path.exists():
        raise FileNotFoundError(zones_path)
    out = Path(out_dir) if out_dir else Path(cfg.processed_dir) / "m1"
    out.mkdir(parents=True, exist_ok=True)

    zones = load_adm2_zones(zones_path)
    raster, raster_kind = _resolve_raster(cfg, raster_path)
    zpop = zone_population_from_raster(zones, raster)

    grid = pd.read_csv(Path(cfg.processed_dir) / "grid" / "adaptive_grid.csv")
    grid["lon"] = (grid["left"] + grid["right"]) / 2.0
    grid["lat"] = (grid["bottom"] + grid["top"]) / 2.0
    bz = assign_blocks_to_zones(grid, zones)
    unmatched = int(bz["zone_id"].isna().sum())

    zone_ids = zones.drop(columns="geometry").merge(zpop, on="zone_id", how="left")
    zpop = zpop.merge(zones.drop(columns="geometry"), on="zone_id", how="left")

    zpop.to_csv(out / "zone_population.csv", index=False)
    bz.to_csv(out / "block_zone.csv", index=False)
    zone_ids.to_csv(out / "zone_ids.csv", index=False)

    partial_written = None
    if write_partial_block_context:
        ctx = bz.dropna(subset=["zone_id"]).merge(
            grid[["block_id", "female_15_64"]], on="block_id", how="left")
        ctx["dist_to_forest_km"] = pd.NA
        ctx["dist_to_post_km"] = pd.NA
        partial = out / "block_context.partial.csv"
        ctx[["block_id", "zone_id", "dist_to_forest_km", "dist_to_post_km",
             "female_15_64"]].to_csv(partial, index=False)
        partial_written = str(partial)

    report = {
        "kind": "public_baseline",
        "official": False,
        "warning": "Public baseline only. NOT official [T] data. Strict compiler "
                   "stays blocked until the gaps below are filled with real data.",
        "raster_used": {"path": str(raster), "kind": raster_kind},
        "zones": {
            "source": str(zones_path),
            "count": int(len(zones)),
            "population_total": float(zpop["population"].sum()),
        },
        "blocks": {
            "count": int(len(grid)),
            "assigned": int(len(bz) - unmatched),
            "unmatched": unmatched,
        },
        "sources": PUBLIC_SOURCES,
        "written": {
            "zone_population": str(out / "zone_population.csv"),
            "block_zone": str(out / "block_zone.csv"),
            "zone_ids": str(out / "zone_ids.csv"),
            "block_context_partial": partial_written,
        },
        "blocking_gaps": GAPS,
    }
    (out / "public_baseline_report.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    return report
