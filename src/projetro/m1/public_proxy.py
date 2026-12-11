"""Public-proxy M1 inputs, explicitly labelled ``official: false``.

This is a *separate* path used when the primary ``[T]`` team tables are not yet
available. It never writes into ``data/contracts`` or the real
``data/processed/m1`` canonical tables; everything lands under
``data/public_proxy`` so it can be re-pointed to real sources later.

Real public inputs used here:
  * OSM ``landuse=industrial`` polygons -> candidate hub points (ODbL)
  * OSM roads / waterways / forest / protected polygons (ODbL)
  * Copernicus GLO-30 derived slope tiles (already built)
  * WorldPop/ADM2 block context + zone population (already built)

``[A]`` assumptions (documented in the manifest) fill only what the spec keeps
as negotiable priors: costs, shares, seasonal weights, penetration, quotes,
site design and product mix. Nothing here is presented as observed data.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from projetro.common.config import DataConfig
from projetro.preprocessing import osm_public
from projetro.preprocessing.public_baseline import load_adm2_zones

PROJ = 32632
PRODUCTS = ("FIG", "OLIVE")
DETOUR = 1.3
SPEED_KMH = 40.0
YEAR = 2026
NW_BBOX = (8.0, 35.9, 9.7, 37.6)  # lon_min, lat_min, lon_max, lat_max

ASSUMPTIONS = [
    "Candidate hubs are representative points of OSM landuse=industrial polygons; "
    "this is not the [T] final candidate-site inventory.",
    "New-build site only: 1,500 m2 footprint, 450 TND/m2 building, 25 TND/m2 land.",
    "Fixed annual opex 15,000 TND; CRF 8% over 15 years.",
    "Water availability assumed true at industrial land; flood setback 100 m.",
    "Product mix FIG/OLIVE split 50/50 of OSM forest area per zone; no species map.",
    "Harvest priors: accessible 0.60, rotation 0.50, yield 700/500 kg/ha, "
    "climate 1.0, burn 0.05.",
    "Demand priors: 0.90 kg/person/period, penetration 0.10, no contracted demand.",
    "Transport: 0.08 TND/kg/km + 8 TND/trip, 500 kg payload at 0.8 load factor; "
    "distances are projected great-circle x 1.3 detour, not road-graph E10.",
    "Seasonal weights uniform; a single planning period is used for the pilot.",
]
SOURCES = {
    "hubs_roads_water_forest_protected": osm_public.SOURCE,
    "slope": "Copernicus GLO-30 DEM, derived slope tiles (already built)",
    "population": "WorldPop 2020 female 15-64 + geoBoundaries ADM2 (already built)",
}


def _period_ids(n: int) -> list[str]:
    if n == 1:
        return [f"{YEAR}-P1"]
    if n == 12:
        return [f"{YEAR}-{m:02d}" for m in range(1, 13)]
    if n == 2:
        return [f"{YEAR}-H1", f"{YEAR}-H2"]
    return [f"{YEAR}-P{i + 1}" for i in range(n)]


def _seasonal_weights(periods_ids: list[str]) -> dict[tuple[str, str], float]:
    """Demo-ish seasonal split (sums to 1 per product). [A] assumption."""
    fig_month = {1: 0.04, 2: 0.03, 3: 0.03, 4: 0.05, 5: 0.07, 6: 0.10,
                 7: 0.14, 8: 0.15, 9: 0.13, 10: 0.12, 11: 0.07, 12: 0.06}
    olive_month = {1: 0.08, 2: 0.10, 3: 0.05, 4: 0.02, 5: 0.01, 6: 0.01,
                   7: 0.01, 8: 0.02, 9: 0.08, 10: 0.12, 11: 0.20, 12: 0.31}
    if len(periods_ids) == 12:
        return {("FIG", f"2026-{m:02d}"): fig_month[m] for m in range(1, 13)} | {
            ("OLIVE", f"2026-{m:02d}"): olive_month[m] for m in range(1, 13)}
    if len(periods_ids) == 2:
        return {("FIG", "2026-H1"): 0.32, ("FIG", "2026-H2"): 0.68,
                ("OLIVE", "2026-H1"): 0.27, ("OLIVE", "2026-H2"): 0.73}
    if len(periods_ids) == 1:
        return {("FIG", periods_ids[0]): 1.0, ("OLIVE", periods_ids[0]): 1.0}
    w = 1.0 / len(periods_ids)
    return {(p, t): w for p in PRODUCTS for t in periods_ids}


def _write(df: pd.DataFrame, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(path, index=False, encoding="utf-8")


class _SlopeSampler:
    """Local max slope (%) in a 5x5 GLO-30 window, from the built slope tiles."""

    def __init__(self, tiles_dir: Path):
        import rasterio

        self._rio = rasterio
        self._tiles = []
        for p in sorted(tiles_dir.glob("tile_*.slope_pct.tif")):
            ds = rasterio.open(p)
            self._tiles.append((ds, ds.bounds))
        self._cache = {}

    def _dataset(self, lon: float, lat: float):
        for ds, b in self._tiles:
            if b.left <= lon <= b.right and b.bottom <= lat <= b.top:
                return ds
        return None

    def sample(self, lon: float, lat: float) -> float:
        key = (round(lon, 5), round(lat, 5))
        if key in self._cache:
            return self._cache[key]
        val = 0.0
        ds = self._dataset(lon, lat)
        if ds is not None:
            row, col = ds.index(lon, lat)
            window = self._rio.windows.Window(col - 2, row - 2, 5, 5)
            arr = ds.read(1, window=window, boundless=True, fill_value=np.nan)
            finite = arr[np.isfinite(arr)]
            if finite.size:
                val = float(np.max(finite))
        val = float(np.nan_to_num(val, nan=0.0, posinf=0.0, neginf=0.0))
        self._cache[key] = val
        return val

    def close(self) -> None:
        for ds, _ in self._tiles:
            ds.close()


def _scope_blocks(cfg: DataConfig, scope: str, max_blocks: int) -> tuple[pd.DataFrame, list[str]]:
    grid = pd.read_csv(Path(cfg.processed_dir) / "grid" / "adaptive_grid.csv")
    grid["lon"] = (grid["left"] + grid["right"]) / 2.0
    grid["lat"] = (grid["bottom"] + grid["top"]) / 2.0
    ctx = pd.read_csv(Path(cfg.processed_dir) / "m1" / "block_context.csv")
    df = grid.merge(ctx, on="block_id", how="inner")
    df = df[df["female_15_64"] > 0].copy()
    if scope == "national":
        return df, sorted(df["zone_id"].unique())

    lon0, lat0, lon1, lat1 = NW_BBOX
    nw = df[(df["lon"].between(lon0, lon1)) & (df["lat"].between(lat0, lat1))]
    if nw.empty:
        nw = df
    counts = (nw[nw["dist_to_forest_km"] <= 7.5]
              .groupby("zone_id")["block_id"].count().sort_values(ascending=False))
    if counts.empty:
        counts = nw.groupby("zone_id")["block_id"].count().sort_values(ascending=False)
    zone = str(counts.index[0])
    zone_df = df[df["zone_id"] == zone]
    forest = zone_df[zone_df["dist_to_forest_km"] <= 7.5]
    anchor = (forest if not forest.empty else zone_df).sort_values(
        "female_15_64", ascending=False).iloc[0]
    d2 = ((zone_df["lon"] - anchor["lon"]) ** 2 + (zone_df["lat"] - anchor["lat"]) ** 2)
    picked = zone_df.assign(_d=d2).sort_values("_d").head(max_blocks).drop(columns="_d")
    return picked, sorted(picked["zone_id"].unique())


def _candidate_hubs(layers: dict, zones, scope_zones: list[str], scope: str,
                    max_sites: int, slope_tiles: Path) -> pd.DataFrame:
    import geopandas as gpd

    ind = layers["industrial"].to_crs(PROJ).copy()
    if ind.empty:
        raise RuntimeError("no OSM industrial polygons in the cached layers")
    ind["area_m2"] = ind.geometry.area
    ind = ind[ind["area_m2"] >= 1000.0].copy()
    ind["geometry"] = ind.representative_point()
    ind = ind.to_crs(4326)
    ind["lon"] = ind.geometry.x
    ind["lat"] = ind.geometry.y

    roads = layers["roads"].to_crs(PROJ)
    water = layers["waterways"].to_crs(PROJ)
    forest = layers["forest"].to_crs(PROJ)
    pts_proj = ind.to_crs(PROJ)
    ind["dist_to_road_m"] = osm_public.nearest_distance_m(pts_proj, roads)
    ind["dist_to_oued_m"] = osm_public.nearest_distance_m(pts_proj, water)
    ind["dist_to_forest_km"] = osm_public.nearest_distance_km(pts_proj, forest)

    prot = layers["protected"].to_crs(4326)
    if prot.empty:
        ind["protected_flag"] = False
    else:
        hit = gpd.sjoin(ind[["geometry"]], prot[["geometry"]], how="left",
                        predicate="within")
        hit = hit[~hit.index.duplicated()]
        ind["protected_flag"] = hit["index_right"].notna().values

    zj = gpd.sjoin(ind[["geometry"]], zones[["zone_id", "geometry"]], how="left",
                   predicate="within")
    zj = zj[~zj.index.duplicated()]
    ind["zone_id"] = zj["zone_id"].values

    sampler = _SlopeSampler(slope_tiles)
    try:
        ind["slope_pct_p90"] = [sampler.sample(x, y) for x, y in zip(ind["lon"], ind["lat"])]
    finally:
        sampler.close()

    if scope != "national":
        keep = ind["zone_id"].isin(scope_zones)
        if int(keep.sum()) < max_sites:
            zsel = zones[zones["zone_id"].isin(scope_zones)].to_crs(PROJ)
            centre = zsel.geometry.unary_union.centroid
            cx, cy = centre.x, centre.y
            near = gpd.GeoDataFrame(
                ind, geometry=gpd.points_from_xy(ind["lon"], ind["lat"]), crs=4326
            ).to_crs(PROJ)
            dist_km = np.hypot(near.geometry.x - cx, near.geometry.y - cy) / 1000.0
            keep = keep | (dist_km <= 80.0).values
        ind = ind[keep & ind["zone_id"].notna().to_numpy()].copy()
    ok = ((ind["slope_pct_p90"] <= 20.0)
          & (ind["dist_to_road_m"] <= 2000.0)
          & (ind["dist_to_oued_m"] >= 100.0)
          & (~ind["protected_flag"].astype(bool)))
    ind = ind[ok].copy()
    if ind.empty:
        raise RuntimeError("no OSM industrial site passed E17 proxy filters")

    ind = ind.sort_values(["dist_to_forest_km", "area_m2"],
                          ascending=[True, False])
    picked = []
    seen: set[str] = set()
    for _, r in ind.iterrows():
        z = str(r["zone_id"])
        if z in seen:
            continue
        picked.append(r)
        seen.add(z)
        if len(picked) >= max_sites:
            break
    if len(picked) < max_sites:
        have_idx = {r.name for r in picked}
        for idx, r in ind.iterrows():
            if idx in have_idx:
                continue
            picked.append(r)
            have_idx.add(idx)
            if len(picked) >= max_sites:
                break

    rows = []
    for i, r in enumerate(picked):
        rows.append({
            "hub_id": f"H{i + 1:03d}",
            "build_option": "new",
            "existing_building_area_m2": 0.0,
            "slope_pct_p90": float(r["slope_pct_p90"]),
            "water_availability": True,
            "dist_to_oued_m": float(r["dist_to_oued_m"]),
            "land_cover_class": "industrial",
            "protected_flag": bool(r["protected_flag"]),
            "dist_to_road_m": float(r["dist_to_road_m"]),
            "building_unit_cost_tnd_per_m2": 450.0,
            "land_cost_tnd": 25.0 * 1500.0,
            "access_work_cost_tnd": 15000.0,
            "electricity_connection_cost_tnd": 12000.0,
            "lon": float(r["lon"]),
            "lat": float(r["lat"]),
        })
    return pd.DataFrame(rows)


def _distance_table(origin_ids, origin_xy, hubs, hub_xy) -> pd.DataFrame:
    from scipy.spatial.distance import cdist

    d = cdist(origin_xy, hub_xy) / 1000.0 * DETOUR
    d = np.maximum(d, 0.01)
    n, m = d.shape
    return pd.DataFrame({
        "origin_id": np.repeat(np.asarray(origin_ids, dtype=object), m),
        "hub_id": np.tile(np.asarray(hubs, dtype=object), n),
        "distance_km": d.ravel(),
        "time_h": (d.ravel() / SPEED_KMH) + 0.25,
        "road_available": d.ravel() <= 400.0,
    })


def build_public_proxy(cfg: DataConfig, *, out_root: str | Path | None = None,
                       scope: str = "pilot", max_blocks: int = 60,
                       max_sites: int = 5, scenarios: int = 1,
                       periods: int = 1) -> dict:
    """Write proxy contracts + derived tables + params under ``out_root``."""
    if scope not in {"pilot", "national"}:
        raise ValueError("scope must be 'pilot' or 'national'")
    out = Path(out_root) if out_root else Path(cfg.processed_dir).parent / "public_proxy"
    m1 = out / "m1"
    contracts = out / "contracts"
    out.mkdir(parents=True, exist_ok=True)

    blocks, scope_zones = _scope_blocks(cfg, scope, max_blocks)
    if scope == "national":
        max_sites = max(max_sites, 1)

    zones = load_adm2_zones(Path(cfg.data_root) / "tunisia_adm2_geoboundaries.geojson")
    layers = osm_public.load_or_extract(cfg)
    slope_tiles = Path(cfg.processed_dir) / "tiles"
    hubs = _candidate_hubs(layers, zones, scope_zones, scope, max_sites, slope_tiles)
    hub_ids = hubs["hub_id"].tolist()

    grid = pd.read_csv(Path(cfg.processed_dir) / "grid" / "adaptive_grid.csv")
    grid["lon"] = (grid["left"] + grid["right"]) / 2.0
    grid["lat"] = (grid["bottom"] + grid["top"]) / 2.0
    bxy = blocks[["lon", "lat"]].to_numpy()
    hxy = hubs[["lon", "lat"]].to_numpy()
    zone_centroids = (blocks.groupby("zone_id")[["lon", "lat"]].mean()
                      .reindex(scope_zones))
    if zone_centroids.isna().any().any():
        raise RuntimeError("a scope zone has no block centroid")
    zdist = _distance_table(zone_centroids.index.tolist(),
                            zone_centroids.to_numpy(), hub_ids, hxy)
    zdist = zdist.rename(columns={"origin_id": "zone_id"})
    if zdist[["distance_km", "time_h"]].isna().any().any():
        raise RuntimeError("zone centroid distance table has NaN")

    bdist = _distance_table(blocks["block_id"].tolist(), bxy, hub_ids, hxy)
    bdist = bdist.rename(columns={"origin_id": "block_id"})

    periods_ids = _period_ids(periods)
    products = list(PRODUCTS)

    ctx = blocks[["block_id", "zone_id", "dist_to_forest_km", "dist_to_post_km",
                  "dist_to_oued_m", "inside_forest"]].copy()
    _write(ctx, m1 / "block_context.csv")
    _write(bdist, m1 / "block_hub_distances.csv")
    _write(zdist, m1 / "zone_hub_distances.csv")
    _write(hubs, contracts / "candidate_sites.csv")

    pop = pd.read_csv(Path(cfg.processed_dir) / "m1" / "zone_population.csv")
    pop = pop[pop["zone_id"].isin(scope_zones)][["zone_id", "population"]]
    _write(pop, m1 / "zone_population.csv")

    forest = layers["forest"].to_crs(PROJ).copy()
    forest["area_ha"] = forest.geometry.area / 10000.0
    forest["geometry"] = forest.representative_point()
    import geopandas as gpd
    fj = gpd.sjoin(forest[["area_ha", "geometry"]],
                   zones[["zone_id", "geometry"]].to_crs(PROJ),
                   how="left", predicate="within")
    fj = fj[~fj.index.duplicated()]
    area_by_zone = fj.groupby("zone_id")["area_ha"].sum().to_dict()

    hz_rows = []
    for z in scope_zones:
        total = float(area_by_zone.get(z, 0.0))
        for p in products:
            for t in periods_ids:
                hz_rows.append({
                    "harvest_zone_id": z, "product_id": p, "m1_period_id": t,
                    "accessible_share": 0.60, "rotation_share": 0.50,
                    "species_area_ha": total / 2.0,
                    "sustainable_yield_kg_per_ha": 700.0 if p == "FIG" else 500.0,
                    "climate_factor_base": 1.0, "burn_share_base": 0.05,
                })
    _write(pd.DataFrame(hz_rows), contracts / "harvest_zone_params.csv")

    if scenarios == 3:
        scen_ids = ["S_base", "S_dry", "S_good"]
        scen_probs = [0.5, 0.3, 0.2]
        scen_factors = {"S_base": 1.0, "S_dry": 0.6, "S_good": 1.3}
        scen_zeta = {"S_base": 1.0, "S_dry": 0.9, "S_good": 1.1}
    elif scenarios == 1:
        scen_ids = ["S0"]
        scen_probs = [1.0]
        scen_factors = {"S0": 1.0}
        scen_zeta = {"S0": 1.0}
    else:
        scen_ids = [f"S{i}" for i in range(scenarios)]
        scen_probs = [1.0 / scenarios] * scenarios
        scen_factors = {s: 1.0 for s in scen_ids}
        scen_zeta = {s: 1.0 for s in scen_ids}

    seasonal_map = _seasonal_weights(periods_ids)
    sea_rows = [{"product_id": p, "m1_period_id": t, "season_weight": w}
                for (p, t), w in seasonal_map.items()]
    _write(pd.DataFrame(sea_rows), contracts / "seasonal_profile.csv")

    _write(pd.DataFrame([{"scenario_id": s, "prob_s": prob,
                          "hub_availability_json": "{}"}
                         for s, prob in zip(scen_ids, scen_probs)]),
           contracts / "scenario_probabilities.csv")

    pop_k = pop.set_index("zone_id")["population"].to_dict()
    cons_p = {"FIG": 0.90, "OLIVE": 0.90}
    buyer_rows = []
    for z in scope_zones:
        popz = float(pop_k.get(z, 0.0))
        for p in products:
            for t in periods_ids:
                kg = popz * 0.04 * cons_p[p] * float(seasonal_map[(p, t)])
                if kg > 0:
                    buyer_rows.append({"zone_id": z, "product_id": p,
                                       "m1_period_id": t,
                                       "contract_demand_kg": round(float(kg), 2)})
    _write(pd.DataFrame(buyer_rows), contracts / "buyer_contract_demand.csv")

    pen = pd.DataFrame({"zone_id": scope_zones, "year": YEAR, "current_pen": 0.10})
    _write(pen, contracts / "penetration_profile.csv")

    producers = blocks[["block_id", "zone_id"]].copy()
    producers["producer_id"] = "P_" + producers["block_id"].astype(str)
    producers["is_active"] = True
    _write(producers[["producer_id", "block_id", "zone_id", "is_active"]],
           contracts / "producer_registry.csv")

    _write(pd.DataFrame([{"origin_id": "*", "destination_id": "*",
                          "road_cost_rate_tnd_per_kg_km": 0.08,
                          "fixed_trip_cost_tnd": 8.0}]),
           contracts / "transport_quotes.csv")

    params = {
        "crf_rate": 0.08, "crf_years": 15,
        "opex_fix_tnd_per_year": {"new": 15000.0},
        "site_design": {"new": {"area_m2": 1500.0,
                                "inbound_kg_per_period": 50000.0,
                                "storage_m3": 500.0}},
        "cons_p": {"FIG": 0.90, "OLIVE": 0.90},
        "zeta_s": scen_zeta,
        "scenario_supply_factor": scen_factors,
        "year": YEAR,
        "d_max_post_km": 10.0, "post_weight_kg": 1.0,
        "post_products": products, "post_penalty_tnd_per_kg": 0.0,
        "trip_payload_kg": 500.0, "trip_load_factor": 0.8,
        "L_max_km": 400.0, "knn": 3 if scope == "pilot" else 5,
        "g_max_percent": 20.0, "d_flood_m": 100.0,
        "forbidden_land_cover": ["water", "wetland", "forest", "wood",
                                 "residential", "protected"],
        "d_road_max_m": 2000.0, "min_retrofit_area_m2": 500.0,
        "allow_new_build": True,
        "budget": 300000.0 * len(hub_ids), "h_max": len(hub_ids),
        "v_min": 0.0, "d_min_km": 0.0,
        "vol_p": {"FIG": 1.0 / 750.0, "OLIVE": 1.0 / 700.0},
        "delta_p": 0.95,
        "holding_cost_kg": 0.005,
        "handling_cost": 0.02,
        "unserved_penalty_supply": 3.0, "unserved_penalty_demand": 10.0,
    }
    (m1 / "compile_params.json").write_text(json.dumps(params, indent=2), encoding="utf-8")

    manifest = {
        "kind": "public_proxy",
        "official": False,
        "scope": scope,
        "warning": "Public proxy for code validation only; re-point to [T] sources "
                   "before any operational decision.",
        "sources": SOURCES,
        "assumptions": ASSUMPTIONS,
        "stats": {
            "blocks": int(len(blocks)), "zones": len(scope_zones),
            "hubs": len(hub_ids), "periods": len(periods_ids),
            "scenarios": len(scen_ids), "products": products,
            "forest_polygons": int(len(layers["forest"])),
            "industrial_polygons": int(len(layers["industrial"])),
            "roads": int(len(layers["roads"])),
        },
        "files": {"m1": str(m1), "contracts": str(contracts)},
    }
    (out / "proxy_manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False),
                                            encoding="utf-8")
    return manifest
