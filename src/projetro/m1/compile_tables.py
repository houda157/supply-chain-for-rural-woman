"""E1-E19 compiler: real contracts + derived tables -> canonical M1 tables (§3.7).

Nothing is fabricated. Missing/placeholder inputs raise :class:`CompileBlocked`
with an explicit list. Outputs are exactly the files consumed by
:mod:`projetro.m1.build_from_data` (sup/dem/tau_col/tau_del/allowed_b/allowed_k/
sites/post + params.json).

Required derived (real) tables in ``data/processed/m1/``:
  block_context.csv        block_id, zone_id, dist_to_forest_km, dist_to_post_km
  block_hub_distances.csv  block_id, hub_id, distance_km, time_h, road_available
  zone_hub_distances.csv   zone_id, hub_id, distance_km, time_h, road_available
  zone_population.csv      zone_id, population
  compile_params.json      scalars/specs (see REQUIRED_PARAMS)

Required real contract CSVs in ``data/contracts/`` (not the flagged examples):
  producer_registry, harvest_zone_params, seasonal_profile,
  scenario_probabilities, buyer_contract_demand, penetration_profile,
  candidate_sites, transport_quotes

Equation use:
  E1  eligible pickers         E2  block capacity prior
  E4  forecast supply          E5  natural quota
  E6  scenario quota cap       E7  seasonal split
  E8  population demand        E9  penetration (current_pen; propagation optional)
  E10 distances (derived)      E11/E12/E14 road cost from quotes
  E15 postal tariff            E16 scenario probabilities (given)
  E17 site feasibility         E18 capex + annualization
  E19 sparse arcs (kNN)
  E3/E13 are not material to the canonical tables in a 1-year horizon (documented).
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd

from projetro.common.config import DataConfig
from projetro.m1 import preprocess as pp

REQUIRED_CONTRACTS = ["producer_registry", "harvest_zone_params", "seasonal_profile",
                      "scenario_probabilities", "buyer_contract_demand",
                      "penetration_profile", "candidate_sites", "transport_quotes"]

REQUIRED_DERIVED = {
    "block_context.csv": ["block_id", "zone_id", "dist_to_forest_km", "dist_to_post_km"],
    "block_hub_distances.csv": ["block_id", "hub_id", "distance_km", "time_h", "road_available"],
    "zone_hub_distances.csv": ["zone_id", "hub_id", "distance_km", "time_h", "road_available"],
    "zone_population.csv": ["zone_id", "population"],
}

REQUIRED_PARAMS = [
    "crf_rate", "crf_years", "opex_fix_tnd_per_year", "site_design",
    "cons_p", "zeta_s", "scenario_supply_factor", "year",
    "d_max_post_km", "post_weight_kg", "post_products", "post_penalty_tnd_per_kg",
    "trip_payload_kg", "trip_load_factor", "L_max_km", "knn",
    "g_max_percent", "d_flood_m", "forbidden_land_cover", "d_road_max_m",
    "min_retrofit_area_m2", "allow_new_build",
    "budget", "h_max", "v_min", "d_min_km",
    "vol_p", "delta_p", "holding_cost_kg",
    "handling_cost", "unserved_penalty_supply", "unserved_penalty_demand",
]

PARAM_DEFAULTS = {"eps0": 0.20, "cap0": 440.0, "d_forest_max_km": 7.5}


class CompileBlocked(Exception):
    def __init__(self, blockers: list[str]):
        self.blockers = blockers
        super().__init__("M1 compile blocked:\n  - " + "\n  - ".join(blockers))


@dataclass
class CompileResult:
    tables: dict[str, pd.DataFrame]
    params: dict
    warnings: list[str] = field(default_factory=list)
    stats: dict = field(default_factory=dict)
    meta: dict = field(default_factory=dict)

    def params_json(self) -> dict:
        hc = self.params["hub_available"]
        return {**{k: v for k, v in self.params.items() if k != "hub_available"},
                "hub_available": [{"scenario_id": s, "hub_id": h, "available": v}
                                  for (s, h), v in hc.items()]}

    def write(self, out_dir: str | Path) -> dict:
        out = Path(out_dir)
        out.mkdir(parents=True, exist_ok=True)
        written = {}
        for name, df in self.tables.items():
            p = out / f"{name}.csv"
            df.to_csv(p, index=False)
            written[name] = str(p)
        (out / "params.json").write_text(json.dumps(self.params_json(), indent=2),
                                         encoding="utf-8")
        written["params"] = str(out / "params.json")
        (out / "compile_report.json").write_text(
            json.dumps({"meta": self.meta, "stats": self.stats, "warnings": self.warnings},
                       indent=2),
            encoding="utf-8")
        written["report"] = str(out / "compile_report.json")
        return written


def m1_dir(cfg: DataConfig) -> Path:
    return Path(cfg.processed_dir) / "m1"


def _cols_ok(df: pd.DataFrame, cols: list[str]) -> list[str]:
    return [c for c in cols if c not in df.columns]


def _empty_cells(df: pd.DataFrame, cols: list[str]) -> list[str]:
    """Required columns that contain at least one empty (NaN) cell."""
    return [c for c in cols if c in df.columns and df[c].isna().any()]


def compile_blockers(cfg: DataConfig, *, m1_root: str | Path | None = None,
                     contracts_dir: str | Path | None = None) -> list[str]:
    blockers: list[str] = []
    root = Path(m1_root) if m1_root else m1_dir(cfg)
    contracts = Path(contracts_dir) if contracts_dir else Path(cfg.contracts_dir)
    for fn, cols in REQUIRED_DERIVED.items():
        p = root / fn
        if not p.exists():
            blockers.append(f"missing derived table {p}")
        else:
            df = pd.read_csv(p)
            miss = _cols_ok(df, cols)
            if miss:
                blockers.append(f"{fn} missing columns {miss}")
            else:
                empty = _empty_cells(df, cols)
                if empty:
                    blockers.append(f"{fn} has empty values in {empty}")
            if fn == "zone_population.csv" and (df["population"] < 0).any():
                blockers.append(f"{fn} has negative population values")
    pp_path = root / "compile_params.json"
    if not pp_path.exists():
        blockers.append(f"missing {pp_path}")
    else:
        params = json.loads(pp_path.read_text(encoding="utf-8"))
        miss = [k for k in REQUIRED_PARAMS if k not in params]
        if miss:
            blockers.append(f"compile_params.json missing keys {miss}")
    for name in REQUIRED_CONTRACTS:
        real = contracts / f"{name}.csv"
        if not real.exists():
            blockers.append(f"contract {name}: {real} absent (placeholder or missing)")
    return blockers


def _contract(cfg: DataConfig, name: str,
              contracts_dir: str | Path | None = None) -> pd.DataFrame:
    p = Path(contracts_dir or cfg.contracts_dir) / f"{name}.csv"
    if not p.exists():
        raise CompileBlocked([f"contract {name}: {p} absent (placeholder or missing)"])
    return pd.read_csv(p)


def _bool(s) -> bool:
    return str(s).strip().lower() in {"true", "1", "yes", "y", "t"}


def compile_m1_tables(cfg: DataConfig, *, out_dir: str | Path | None = None,
                      m1_root: str | Path | None = None,
                      contracts_dir: str | Path | None = None,
                      label: str = "real_compiled",
                      meta_extra: dict | None = None) -> CompileResult:
    blockers = compile_blockers(cfg, m1_root=m1_root, contracts_dir=contracts_dir)
    if blockers:
        raise CompileBlocked(blockers)

    root = Path(m1_root) if m1_root else m1_dir(cfg)
    contracts = Path(contracts_dir) if contracts_dir else Path(cfg.contracts_dir)

    def contract(name: str) -> pd.DataFrame:
        return _contract(cfg, name, contracts)

    params = {**PARAM_DEFAULTS, **json.loads((root / "compile_params.json")
                                             .read_text(encoding="utf-8"))}
    warn: list[str] = []

    grid = pd.read_csv(Path(cfg.processed_dir) / "grid" / "adaptive_grid.csv")
    grid["lon"] = (grid["left"] + grid["right"]) / 2.0
    grid["lat"] = (grid["bottom"] + grid["top"]) / 2.0
    ctx = pd.read_csv(root / "block_context.csv")
    n0 = len(grid)
    blocks = grid.merge(ctx, on="block_id", how="inner")
    if len(blocks) < n0:
        if label == "public_proxy":
            warn.append(f"public proxy scope: {len(blocks)}/{n0} grid cells (by design)")
        else:
            warn.append(f"{n0 - len(blocks)} grid cells dropped: no block_context row")

    bdist = pd.read_csv(root / "block_hub_distances.csv")
    bdist["road_available"] = bdist["road_available"].map(_bool)
    zdist = pd.read_csv(root / "zone_hub_distances.csv")
    zdist["road_available"] = zdist["road_available"].map(_bool)

    # --- E1 eligible women -------------------------------------------------
    e1 = pp.e1_eligible_women(
        dict(zip(blocks["block_id"], blocks["female_15_64"])),
        dict(zip(blocks["block_id"], blocks["dist_to_forest_km"])),
        eps0=float(params["eps0"]), d_forest_max_km=float(params["d_forest_max_km"]))

    # --- E2 capacity + registry -------------------------------------------
    reg = contract("producer_registry")
    reg = reg[reg["is_active"].map(_bool)]
    active = reg.groupby("block_id")["producer_id"].nunique()
    cap_b = pp.e2_block_cap([], cap0=float(params["cap0"]))
    blocks["N0"] = blocks["block_id"].map(active).fillna(0.0)
    blocks["cap_b"] = cap_b
    blocks["M_pot"] = blocks["block_id"].map(lambda b: e1[b]["M_pot"])

    # --- E5/E6 quota, E4 forecast, E7 seasonal ----------------------------
    hz = contract("harvest_zone_params")
    sea = contract("seasonal_profile")
    periods = sorted(sea["m1_period_id"].unique())
    products = sorted(set(hz["product_id"]) | set(sea["product_id"]))
    sea_map = {(r["product_id"], r["m1_period_id"]): float(r["season_weight"])
               for _, r in sea.iterrows()}
    for p in products:
        s = sum(sea_map.get((p, t), 0.0) for t in periods)
        if abs(s - 1.0) > 1e-3:
            blockers.append(f"seasonal_profile for {p} sums to {s:.4f}, must be 1")

    area_zp = hz.groupby(["harvest_zone_id", "product_id"])["species_area_ha"].mean()
    mix: dict[str, dict[str, float]] = {}
    for z, grp in area_zp.groupby(level=0):
        tot = float(grp.sum())
        if tot > 0:
            mix[z] = {p: float(v) / tot for (zz, p), v in grp.items() if zz == z}

    scen = contract("scenario_probabilities")
    if abs(float(scen["prob_s"].sum()) - 1.0) > 1e-6:
        blockers.append(f"scenario probabilities sum to {scen['prob_s'].sum()}, must be 1")

    quota_base: dict[tuple[str, str, str], float] = {}
    for _, r in hz.iterrows():
        q = pp.e5_natural_quota(r["accessible_share"], r["rotation_share"],
                                r["species_area_ha"], r["sustainable_yield_kg_per_ha"],
                                r["climate_factor_base"], r["burn_share_base"])
        quota_base[(r["harvest_zone_id"], r["product_id"], r["m1_period_id"])] = q

    zones = sorted(blocks["zone_id"].unique())
    blocks_in_zone = {z: blocks.loc[blocks["zone_id"] == z, "block_id"].tolist()
                      for z in zones}
    n0_map = dict(zip(blocks["block_id"], blocks["N0"]))

    sup_rows = []
    for _, srow in scen.iterrows():
        s = srow["scenario_id"]
        factor = float(params["scenario_supply_factor"][s])
        for z in zones:
            bl = blocks_in_zone[z]
            s_hat = {}
            for b in bl:
                n0b = float(n0_map[b])
                if n0b <= 0 or z not in mix:
                    continue
                for p, v in pp.e4_forecast_supply(n0b, cap_b, mix[z]).items():
                    s_hat[f"{b}|{p}"] = v
            if not s_hat:
                continue
            q_annual = {}
            for p in products:
                q_annual[p] = sum(quota_base.get((z, p, t), 0.0) for t in periods) * factor
            scaled = pp.e6_scenario_supply(s_hat, q_annual, bl)
            split = pp.e7_seasonal_supply(scaled, sea_map, periods)
            for (b, p, t), v in split.items():
                sup_rows.append({"scenario_id": s, "block_id": b, "product_id": p,
                                 "m1_period_id": t, "supply_kg": v})

    # --- E8 demand ---------------------------------------------------------
    zpop = pd.read_csv(root / "zone_population.csv")
    pop_k = dict(zip(zpop["zone_id"], zpop["population"]))
    pen = contract("penetration_profile")
    pen["year"] = pen["year"].astype(int)
    year = int(params["year"])
    pen_k = {}
    for z, grp in pen.groupby("zone_id"):
        exact = grp[grp["year"] == year]
        row = exact.iloc[0] if len(exact) else grp.sort_values("year").iloc[-1]
        pen_k[z] = float(row["current_pen"])
    missing = [z for z in zones if z not in pop_k or z not in pen_k]
    if missing:
        blockers.append(f"zone_population/penetration missing zones: {missing[:8]}")

    demB = contract("buyer_contract_demand")
    demB_map = {(r["zone_id"], r["product_id"], r["m1_period_id"]): float(r["contract_demand_kg"])
                for _, r in demB.iterrows()}
    cons_p = {p: float(v) for p, v in params["cons_p"].items()}
    missing = [p for p in products if p not in cons_p]
    if missing:
        blockers.append(f"compile_params.cons_p missing products: {missing}")

    dem_rows = []
    for _, srow in scen.iterrows():
        s = srow["scenario_id"]
        zeta = float(params["zeta_s"][s])
        for z in zones:
            for p in products:
                sd = {t: sea_map.get((p, t), 0.0) for t in periods}
                for t in periods:
                    d = pp.e8_demand(zeta, pop_k.get(z, 0.0), pen_k.get(z, 0.0),
                                     cons_p.get(p, 0.0), sd,
                                     demB_map.get((z, p, t), 0.0), t=t)
                    dem_rows.append({"scenario_id": s, "zone_id": z, "product_id": p,
                                     "m1_period_id": t, "demand_kg": d})

    # --- E11/E12/E14 road cost from quotes --------------------------------
    quotes = contract("transport_quotes")
    payload = float(params["trip_payload_kg"])
    lf = float(params["trip_load_factor"])
    if payload <= 0 or not 0 < lf <= 1:
        blockers.append("trip_payload_kg>0 and 0<trip_load_factor<=1 required")

    dist_bh = {(r["block_id"], r["hub_id"]): (float(r["distance_km"]), float(r["time_h"]),
                                              bool(r["road_available"]))
               for _, r in bdist.iterrows()}
    dist_zh = {(r["zone_id"], r["hub_id"]): (float(r["distance_km"]), float(r["time_h"]),
                                             bool(r["road_available"]))
               for _, r in zdist.iterrows()}
    qmap = {}
    for _, r in quotes.iterrows():
        qmap[(r["origin_id"], r["destination_id"])] = (
            float(r["road_cost_rate_tnd_per_kg_km"]), float(r["fixed_trip_cost_tnd"]))

    def _tau(quote_key: tuple[str, str], dist_entry: tuple[float, float, bool]) -> float | None:
        quote = qmap.get(quote_key, qmap.get(("*", "*")))
        if quote is None:
            return None
        rate, fixed = quote
        return rate * dist_entry[0] + fixed / (payload * lf)

    tau_col_base = {}
    for (b, h), de in dist_bh.items():
        if not de[2]:
            continue
        t = _tau((b, h), de)
        if t is not None:
            tau_col_base[(b, h)] = t
    tau_del_base = {}
    for (z, h), de in dist_zh.items():
        if not de[2]:
            continue
        t = _tau((h, z), de)  # delivery quote is (hub -> zone)
        if t is not None:
            tau_del_base[(z, h)] = t

    # --- E15 postal --------------------------------------------------------
    post_products = set(params["post_products"])
    # E15: p_b^post = tariff/wbar, psi_b^post = psi0 + psi1*lead_b
    post_cost_kg = (pp.e15_cost_per_kg(float(params["post_weight_kg"]))
                    + float(params["post_penalty_tnd_per_kg"]))
    psi1 = float(params.get("post_penalty_per_lead_hour", 0.0))

    # --- E17/E18 sites -----------------------------------------------------
    sites_df = contract("candidate_sites")
    crf = pp.e18_crf(float(params["crf_rate"]), int(params["crf_years"]))
    missing_opts = [o for o in sites_df["build_option"].unique()
                    if o not in params["site_design"] or o not in params["opex_fix_tnd_per_year"]]
    if missing_opts:
        blockers.append(f"compile_params.site_design/opex_fix missing build options {missing_opts}")
    site_rows = []
    hub_xy = {}
    for _, r in sites_df.iterrows():
        opt = r["build_option"]
        if opt not in params["site_design"] or opt not in params["opex_fix_tnd_per_year"]:
            continue
        area = float(r["existing_building_area_m2"]) if opt.startswith("retrofit") \
            else float(params["site_design"][opt]["area_m2"])
        ok = pp.e17_feasible(
            g_h=float(r["slope_pct_p90"]), g_max=float(params["g_max_percent"]),
            water_ok=_bool(r["water_availability"]), d_oued_m=float(r["dist_to_oued_m"]),
            d_flood_m=float(params["d_flood_m"]), land_cover=str(r["land_cover_class"]),
            forbidden_classes=set(params["forbidden_land_cover"]),
            protected=_bool(r["protected_flag"]), d_road_m=float(r["dist_to_road_m"]),
            d_road_max_m=float(params["d_road_max_m"]), build_option=opt,
            existing_building_area_m2=float(r["existing_building_area_m2"]),
            min_retrofit_area_m2=float(params["min_retrofit_area_m2"]),
            allow_new_build=bool(params["allow_new_build"]))
        if not ok:
            warn.append(f"site {r['hub_id']}/{opt} infeasible (E17) -> excluded")
            continue
        if opt.startswith("retrofit"):
            capex = pp.e18_capex_retrofit(area, float(r["building_unit_cost_tnd_per_m2"]))
        else:
            capex = (float(r["land_cost_tnd"])
                     + float(r["building_unit_cost_tnd_per_m2"]) * area
                     + float(r["access_work_cost_tnd"])
                     + float(r["electricity_connection_cost_tnd"]))
        f = pp.e18_annualized(capex, crf, float(params["opex_fix_tnd_per_year"][opt]))
        d = params["site_design"][opt]
        site_rows.append({"hub_id": r["hub_id"], "build_option": opt,
                          "fixed_tnd_per_year": f,
                          "inbound_capacity_kg_per_period": float(d["inbound_kg_per_period"]),
                          "storage_capacity_m3": float(d["storage_m3"]),
                          "capex_tnd": capex,
                          "lon": float(r["lon"]), "lat": float(r["lat"])})
        hub_xy[r["hub_id"]] = (float(r["lon"]), float(r["lat"]))
    if not site_rows:
        blockers.append("no feasible candidate sites after E17")

    # --- E16 scene hub availability + E19 arcs ----------------------------
    hub_available: dict[tuple[str, str], bool] = {}
    allowed_b_rows, allowed_k_rows, tau_col_rows, tau_del_rows = [], [], [], []
    hubs = sorted(hub_xy)
    for _, srow in scen.iterrows():
        s = srow["scenario_id"]
        raw = json.loads(srow["hub_availability_json"]) if srow["hub_availability_json"] else {}
        avail = {h: bool(raw.get(h, True)) for h in hubs}
        for h in hubs:
            hub_available[(s, h)] = avail[h]
        av_hubs = [h for h in hubs if avail[h]]
        tau_c = {k: v for k, v in tau_col_base.items() if k[1] in av_hubs}
        road_c = {(b, h): dist_bh[(b, h)][2] for (b, h) in tau_c}
        arcs_b = pp.e19_feasible_arcs(
            tau_c, {k: dist_bh[k][0] for k in tau_c}, {k: dist_bh[k][1] for k in tau_c},
            L_max_km=float(params["L_max_km"]),
            T_max_fresh_h=params.get("T_max_fresh_h"), fresh=False,
            hub_available=avail, road_available=road_c, knn=int(params["knn"]))
        for b, hs in arcs_b.items():
            for h in hs:
                allowed_b_rows.append({"scenario_id": s, "block_id": b, "hub_id": h})
                tau_col_rows.append({"scenario_id": s, "block_id": b, "hub_id": h,
                                     "cost_tnd_per_kg": tau_c[(b, h)]})

        tau_d = {k: v for k, v in tau_del_base.items() if k[1] in av_hubs}
        road_d = {(z, h): dist_zh[(z, h)][2] for (z, h) in tau_d}
        arcs_k = pp.e19_feasible_arcs(
            tau_d, {k: dist_zh[k][0] for k in tau_d}, {k: dist_zh[k][1] for k in tau_d},
            L_max_km=float(params["L_max_km"]),
            T_max_fresh_h=params.get("T_max_fresh_h"), fresh=False,
            hub_available=avail, road_available=road_d, knn=int(params["knn"]))
        for z, hs in arcs_k.items():
            for h in hs:
                allowed_k_rows.append({"scenario_id": s, "zone_id": z, "hub_id": h})
                tau_del_rows.append({"scenario_id": s, "hub_id": h, "zone_id": z,
                                     "cost_tnd_per_kg": tau_d[(z, h)]})

    # --- E15 post rows -----------------------------------------------------
    post_rows = []
    if post_products:
        for _, srow in scen.iterrows():
            s = srow["scenario_id"]
            for _, b in blocks.iterrows():
                if float(b["dist_to_post_km"]) <= float(params["d_max_post_km"]):
                    lead = float(b.get("post_lead_h", 0.0) or 0.0)
                    post_rows.append({"scenario_id": s, "block_id": b["block_id"],
                                      "post_cost_tnd_per_kg": post_cost_kg + psi1 * lead})

    if blockers:
        raise CompileBlocked(blockers)

    tables = {
        "sup": pd.DataFrame(sup_rows, columns=["scenario_id", "block_id", "product_id",
                                               "m1_period_id", "supply_kg"]),
        "dem": pd.DataFrame(dem_rows, columns=["scenario_id", "zone_id", "product_id",
                                               "m1_period_id", "demand_kg"]),
        "tau_col": pd.DataFrame(tau_col_rows, columns=["scenario_id", "block_id", "hub_id",
                                                       "cost_tnd_per_kg"]),
        "tau_del": pd.DataFrame(tau_del_rows, columns=["scenario_id", "hub_id", "zone_id",
                                                       "cost_tnd_per_kg"]),
        "allowed_b": pd.DataFrame(allowed_b_rows, columns=["scenario_id", "block_id", "hub_id"]),
        "allowed_k": pd.DataFrame(allowed_k_rows, columns=["scenario_id", "zone_id", "hub_id"]),
        "sites": pd.DataFrame(site_rows, columns=["hub_id", "build_option",
                                                   "fixed_tnd_per_year",
                                                   "inbound_capacity_kg_per_period",
                                                   "storage_capacity_m3", "capex_tnd",
                                                   "lon", "lat"]),
    }
    if post_rows:
        tables["post"] = pd.DataFrame(post_rows, columns=["scenario_id", "block_id",
                                                          "post_cost_tnd_per_kg"])

    out_params = {
        "vol_p": {p: float(v) for p, v in params["vol_p"].items()},
        "hub_available": hub_available,
        "c_hand": float(params["handling_cost"]),
        "psi_sup": float(params["unserved_penalty_supply"]),
        "phi_p": {p: float(params["unserved_penalty_demand"]) for p in products},
        "eta_p": {p: float(params["holding_cost_kg"]) for p in products},
        "delta_p": {p: float(params["delta_p"]) for p in products},
        "prob": dict(zip(scen["scenario_id"], scen["prob_s"].astype(float))),
        "budget": float(params["budget"]), "h_max": int(params["h_max"]),
        "v_min": float(params["v_min"]), "d_min_km": float(params["d_min_km"]),
        "allow_new_build": bool(params["allow_new_build"]),
        "meta": {"kind": label, "official": label == "real_compiled", "year": year,
                 "generated_from": "E1-E19 compiler", **(meta_extra or {})},
    }
    stats = {"n_blocks": int(len(blocks)), "n_sites": len(site_rows),
             "n_scenarios": len(scen), "n_periods": len(periods),
             "n_products": len(products), "sup_rows": len(tables["sup"]),
             "dem_rows": len(tables["dem"]), "n_arcs_block": len(tables["allowed_b"]),
             "n_arcs_zone": len(tables["allowed_k"]),
             "national_female": float(grid["female_15_64"].sum())}
    result = CompileResult(tables=tables, params=out_params, warnings=warn, stats=stats,
                           meta=out_params["meta"])
    if out_dir is not None:
        result.write(out_dir)
    return result
