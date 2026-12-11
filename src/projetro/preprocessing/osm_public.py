"""Real public layers from the local OSM PBF (no synthetic data).

Extracts forest/wood polygons, post offices, waterways and protected areas, then
computes per-block distances used by M1:
  dist_to_forest_km (E1), dist_to_post_km (E15), dist_to_oued_m (E17 helper).

Distances use an equidistant projection (UTM 32N, EPSG:32632). OSM coverage is
real but incomplete (esp. forest); this is a public baseline, never official
[T] data. Nothing is guessed: a missing layer distances to +inf, which makes a
block ineligible rather than silently close.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

PBF_FILENAME = "tunisia-260925.osm.pbf"
GPKG_NAME = "osm_public_layers.gpkg"
PROJ = 32632
FOREST_TAGS = {"forest", "wood"}
WATERWAY_TAGS = {"river", "stream", "canal", "drain", "ditch", "wadi", "dam"}
ROAD_CLASSES = {"motorway", "trunk", "primary", "secondary", "tertiary",
                "unclassified", "residential", "service", "track"}
LAYERS = ("forest", "post_offices", "waterways", "protected",
          "industrial", "roads")
SOURCE = {
    "pbf": PBF_FILENAME,
    "url": "https://download.geofabrik.de/africa/tunisia.html",
    "license": "ODbL 1.0 (OpenStreetMap contributors)",
    "provenance_tag": "[K]",
}


def pbf_path(cfg, explicit: str | Path | None = None) -> Path:
    p = Path(explicit) if explicit else Path(cfg.data_root) / PBF_FILENAME
    if not p.exists():
        raise FileNotFoundError(p)
    return p


def extract_layers(pbf: str | Path) -> dict[str, "object"]:
    import geopandas as gpd
    import pyogrio

    pbf = Path(pbf)
    mp = pyogrio.read_dataframe(
        pbf, layer="multipolygons",
        columns=["osm_id", "name", "landuse", "natural", "boundary", "other_tags"])
    landuse = mp["landuse"].astype(str)
    natural = mp["natural"].astype(str)
    forest = mp[landuse.isin(FOREST_TAGS) | natural.isin(FOREST_TAGS)].copy()
    forest = forest[["osm_id", "name", "geometry"]]
    boundary = mp["boundary"].astype(str)
    other = mp["other_tags"].astype(str)
    protected = mp[boundary.str.contains("protected", na=False)
                   | other.str.contains("protect_class", na=False)].copy()
    protected = protected[["osm_id", "name", "geometry"]]
    industrial = mp[landuse == "industrial"].copy()
    industrial = industrial[["osm_id", "name", "geometry"]]
    del mp

    pts = pyogrio.read_dataframe(pbf, layer="points",
                                 columns=["osm_id", "name", "other_tags"])
    post = pts[pts["other_tags"].astype(str).str.contains("post_office", na=False)].copy()
    post = post[["osm_id", "name", "geometry"]]
    del pts

    lines = pyogrio.read_dataframe(pbf, layer="lines",
                                   columns=["osm_id", "name", "waterway", "highway"])
    ww = lines["waterway"].astype(str)
    water = lines[ww.isin(WATERWAY_TAGS)].copy()
    water = water[["osm_id", "name", "waterway", "geometry"]]
    hw = lines["highway"].astype(str)
    roads = lines[hw.isin(ROAD_CLASSES)].copy()
    roads = roads[["osm_id", "name", "highway", "geometry"]]
    del lines

    out = {"forest": forest, "post_offices": post,
           "waterways": water, "protected": protected,
           "industrial": industrial, "roads": roads}
    for k, g in out.items():
        out[k] = g.to_crs(PROJ) if not g.empty else g.set_crs(PROJ, allow_override=True)
    return out


def write_layers(layers: dict, path: str | Path) -> Path:
    import pyogrio

    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        path.unlink()
    for name, gdf in layers.items():
        pyogrio.write_dataframe(gdf, path, layer=name, driver="GPKG")
    return path


def read_layers(path: str | Path) -> dict:
    import geopandas as gpd
    import pyogrio

    path = Path(path)
    present = {str(r[0]) for r in pyogrio.list_layers(path)}
    return {name: gpd.read_file(path, layer=name)
            for name in LAYERS if name in present}


def load_or_extract(cfg, *, pbf: str | Path | None = None,
                    layers_path: str | Path | None = None,
                    force: bool = False) -> dict:
    gpkg = Path(layers_path) if layers_path else Path(cfg.processed_dir) / "osm" / GPKG_NAME
    if gpkg.exists() and not force:
        cached = read_layers(gpkg)
        if all(name in cached for name in LAYERS):
            return cached
    layers = extract_layers(pbf_path(cfg, pbf))
    write_layers(layers, gpkg)
    return layers


def nearest_distance_km(points, features) -> np.ndarray:
    """Nearest distance (km) from each point to any feature geometry (projected)."""
    import shapely

    n = len(points)
    if features is None or features.empty:
        return np.full(n, np.inf)
    tree = shapely.STRtree(features.geometry.values)
    res = tree.query_nearest(points.geometry.values, return_distance=True)
    idx, dist = res
    if isinstance(idx, tuple):  # pragma: no cover - shapely variant
        idx, dist = idx
    idx = np.asarray(idx)
    dist = np.asarray(dist, dtype="float64")
    if idx.ndim == 2:
        ii = idx[0] if idx.shape[0] == 2 else idx[:, 0]
        dd = dist if dist.ndim == 1 else dist[:, 0]
    else:
        ii, dd = idx, dist
    out = np.full(n, np.inf)
    out[np.asarray(ii, dtype=int)] = dd
    return out / 1000.0


def nearest_distance_m(points, features) -> np.ndarray:
    return nearest_distance_km(points, features) * 1000.0


def compute_context(points_ll, zones, layers: dict) -> pd.DataFrame:
    """points_ll: GeoDataFrame EPSG:4326 with block_id; zones: ADM2 GeoDataFrame."""
    import geopandas as gpd

    from projetro.preprocessing.public_baseline import assign_blocks_to_zones

    df = pd.DataFrame(points_ll[["block_id"]].copy())
    bz = assign_blocks_to_zones(points_ll, zones)
    df = df.merge(bz, on="block_id", how="left")

    pts = points_ll.to_crs(PROJ)
    forest = layers["forest"].to_crs(PROJ)
    post = layers["post_offices"].to_crs(PROJ)
    water = layers["waterways"].to_crs(PROJ)

    df["dist_to_forest_km"] = nearest_distance_km(pts, forest)
    df["dist_to_post_km"] = nearest_distance_km(pts, post)
    df["dist_to_oued_m"] = nearest_distance_km(pts, water) * 1000.0
    if not forest.empty:
        inside = gpd.sjoin(pts[["block_id", "geometry"]], forest[["geometry"]],
                           how="left", predicate="within")
        hit = set(inside.loc[inside.index_right.notna(), "block_id"])
        df.loc[df["block_id"].isin(hit), "dist_to_forest_km"] = 0.0
    return df


def build_block_context(cfg, *, out_dir: str | Path | None = None,
                        pbf: str | Path | None = None,
                        layers_path: str | Path | None = None,
                        layers: dict | None = None,
                        force: bool = False) -> dict:
    import geopandas as gpd

    from projetro.preprocessing.public_baseline import load_adm2_zones

    grid = pd.read_csv(Path(cfg.processed_dir) / "grid" / "adaptive_grid.csv")
    grid["lon"] = (grid["left"] + grid["right"]) / 2.0
    grid["lat"] = (grid["bottom"] + grid["top"]) / 2.0
    pts = gpd.GeoDataFrame(grid[["block_id", "lon", "lat"]].copy(),
                           geometry=gpd.points_from_xy(grid["lon"], grid["lat"]),
                           crs=4326)
    zones = load_adm2_zones(Path(cfg.data_root) / "tunisia_adm2_geoboundaries.geojson")
    if layers is None:
        layers = load_or_extract(cfg, pbf=pbf, layers_path=layers_path, force=force)

    ctx = compute_context(pts, zones, layers)
    matched = ctx.dropna(subset=["zone_id"]).copy()
    dropped = int(ctx["zone_id"].isna().sum())
    matched["inside_forest"] = matched["dist_to_forest_km"] <= 1e-9

    out = Path(out_dir) if out_dir else Path(cfg.processed_dir) / "m1"
    out.mkdir(parents=True, exist_ok=True)
    cols = ["block_id", "zone_id", "dist_to_forest_km", "dist_to_post_km",
            "dist_to_oued_m", "inside_forest"]
    matched[cols].to_csv(out / "block_context.csv", index=False)

    forest = matched["dist_to_forest_km"]
    post = matched["dist_to_post_km"]
    report = {
        "kind": "osm_public",
        "official": False,
        "warning": "OSM-derived public baseline; forest coverage is real but "
                   "incomplete. Not official [T] data.",
        "source": SOURCE,
        "layers": {
            "forest_polygons": int(len(layers["forest"])),
            "post_offices": int(len(layers["post_offices"])),
            "waterways": int(len(layers["waterways"])),
            "protected_areas": int(len(layers["protected"])),
        },
        "blocks": {
            "total": int(len(ctx)),
            "written": int(len(matched)),
            "dropped_no_zone": dropped,
            "within_7_5km_forest": int((forest <= 7.5).sum()),
            "inside_forest": int((forest <= 1e-9).sum()),
            "forest_median_km": float(np.nanmedian(forest)),
            "post_median_km": float(np.nanmedian(post)),
        },
        "written": str(out / "block_context.csv"),
    }
    (out / "osm_public_report.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    return report
