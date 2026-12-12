"""Vault adapter for M1: read the vault CSV contract, fill :class:`M1Inputs`, solve, write.

Contract: ``docs/vault/Modules/M1 - Localisation des hubs.md`` (sections 2, 3.1, 3.7, 4)
and ``docs/vault/00 - Récapitulatif/Catalogue des fichiers.md`` (exact file and column
names). The MILP itself is Talel's ``projetro.m1.model`` and is used unchanged: this
module only maps data onto its existing input structure, then fixes a few variable
bounds after the model is built (no equation is added or changed):

* ``u[S0, b]`` and ``zbar[S0, z]`` have upper bound 0 (no unserved point or zone in S0);
* ``I[s, h, p, t]`` has upper bound 0 for non-stockable products (vault 3.2: stock is 0
  for a product with ``stockable = 0``).

Data mapping (vault -> model):

* block ``b``      = one productrice (``rayon_agregation_m`` = 0) or a grid cell of
                     productrices represented by its largest supplier (> 0);
* period ``t``     = integer ``semaine`` of ``offres.csv``;
* ``sup``          = P1 (declared offer x ``facteur_offre``, then quota cap);
* ``dem``          = P1 (``facteur_demande`` x ``demande_base`` + grouped orders);
* ``tau_col``, ``tau_del`` = P2 (round-trip cost per kg, best vehicle type);
* sites, ``f``, ``capex`` = P3 (admissibility filters, annualised fixed cost over the
                     data horizon);
* allowed arcs     = P4 (categories, ``distance_max_rattachement_km``,
                     ``temps_max_frais_min``, ``k_hubs_candidats``, S0 fallback);
* ``G`` / ``vol_p`` = ``capacite_stockage_kg`` / ``coef_volume`` (weighted kg, as M3);
* La Poste from the productrice is disabled by the data: no block is post-eligible.

Every numeric value comes from the CSV files; nothing is hard-coded.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field, replace
from pathlib import Path

import pandas as pd

from projetro.common.gurobi_utils import configure_model, solve_and_report
from projetro.common.io import MissingDataError
from projetro.common.validation import ValidationError, check_objective_tolerance
from projetro.m1.inputs import M1Inputs
from projetro.m1.model import build_m1_model, extract_solution, objective_from_solution
from projetro.m1.preprocess import (
    e6_scenario_supply, e12_collection_cost_per_kg, e14_delivery_cost_per_kg,
    e17_feasible, e18_annualized, e18_crf, e19_feasible_arcs,
)

BASE_SCENARIO = "S0"
CATEGORIES = ("frais", "seche", "fini")
QUOTA_CATEGORIES = ("frais", "seche")
VEHICLE_TYPES = ("camionnette", "4x4")  # vault 2.2: the `location` type is not used
EARTH_RADIUS_M = 6_371_000.0  # physical constant, only for the optional grid aggregation

OUTPUT_COLUMNS = {
    "hubs.csv": ["hub_id", "option_construction", "capacite_stockage_kg",
                 "capacite_traitement_kg_semaine", "accepte_frais", "accepte_seche",
                 "accepte_fini", "cout_fixe_transfert_dt"],
    "affectation_productrices.csv": ["productrice_id", "hub_id"],
    "affectation_zones.csv": ["zone_id", "hub_id"],
    "affectation_scenarios_M1.csv": ["scenario_id", "type_element", "element_id", "hub_id"],
    "kpi_M1.csv": ["semaine", "indicateur", "element_id", "valeur", "unite"],
}

VARIANTS = {0: "expected", 1: "worst", 2: "cvar"}


# ---------------------------------------------------------------------------
# Reading
# ---------------------------------------------------------------------------
def _read(data_dir: Path, name: str, columns: list[str], *, required: bool = True
          ) -> pd.DataFrame | None:
    path = data_dir / name
    if not path.exists():
        if required:
            raise MissingDataError(f"M1: missing file {path} (columns: {columns})")
        return None
    try:
        df = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8")
    except pd.errors.EmptyDataError:
        if required:
            raise MissingDataError(
                f"M1: file {path} is empty (no header); run dirs are rebuilt "
                "from scratch on every run — rerun the scenario, and do not "
                "run two scenarios into the same run dir at the same time") from None
        return None
    df.columns = [c.strip() for c in df.columns]
    missing = [c for c in columns if c not in df.columns]
    if missing:
        raise ValidationError(f"M1: {name} lacks columns {missing}")
    for c in df.columns:
        df[c] = df[c].str.strip()
    return df


def _num(value) -> float:
    if value is None or value == "":
        raise ValidationError("M1: empty numeric cell where a number is required")
    return float(value)


class _Params:
    """Scalar parameters of ``parametres.csv`` (column ``cle`` -> ``valeur``)."""

    def __init__(self, df: pd.DataFrame):
        self._v = {r["cle"]: r["valeur"] for _, r in df.iterrows()}

    def get(self, key: str) -> float:
        if key not in self._v or self._v[key] == "":
            raise MissingDataError(f"M1: parametres.csv has no value for `{key}`")
        return float(self._v[key])

    def opt(self, key: str) -> float | None:
        v = self._v.get(key, "")
        return None if v == "" else float(v)


@dataclass
class _Arc:
    km: float
    minutes: float
    climb: float
    accessible: bool


@dataclass
class VaultContext:
    """What the adapter knows beyond M1Inputs (needed for the vault outputs/KPIs)."""
    scenarios: list[str]
    weeks: list[int]
    productrices: list[str]
    block_of: dict[str, str]
    zones: list[str]
    sites_rows: dict[tuple[str, str], dict]
    stockable: dict[str, bool]
    best_vehicle: dict[tuple[str, str, str], str]
    matrices: dict[str, dict[tuple[str, str, str], _Arc]]
    variant: str
    cvar_alpha: float
    lambda_risk: float
    mip_gap: float | None
    time_limit_s: float | None
    notes: list[str] = field(default_factory=list)


# ---------------------------------------------------------------------------
# Preprocessing P1-P4 -> M1Inputs
# ---------------------------------------------------------------------------
def _load_matrix(df: pd.DataFrame) -> dict[tuple[str, str, str], _Arc]:
    out = {}
    for r in df.itertuples(index=False):
        if r.type_vehicule not in VEHICLE_TYPES:
            continue
        out[(r.from_id, r.to_id, r.type_vehicule)] = _Arc(
            _num(r.km), _num(r.minutes), _num(r.montee_m), _num(r.accessible) == 1)
    return out


def _blocks(prods: pd.DataFrame, total_offer: dict[str, float], radius_m: float
            ) -> dict[str, str]:
    """productrice_id -> block_id. One productrice per block unless radius_m > 0."""
    ids = list(prods["point_id"])
    if radius_m <= 0:
        return {i: i for i in ids}
    lat = {r.point_id: _num(r.lat) for r in prods.itertuples(index=False)}
    lon = {r.point_id: _num(r.lon) for r in prods.itertuples(index=False)}
    lat0 = math.radians(sum(lat.values()) / len(lat))
    cells: dict[tuple[int, int], list[str]] = {}
    for i in ids:
        x = math.radians(lon[i]) * EARTH_RADIUS_M * math.cos(lat0)
        y = math.radians(lat[i]) * EARTH_RADIUS_M
        cells.setdefault((math.floor(x / radius_m), math.floor(y / radius_m)), []).append(i)
    block_of = {}
    for members in cells.values():
        rep = sorted(members, key=lambda i: (-total_offer.get(i, 0.0), i))[0]
        for i in members:
            block_of[i] = rep
    return block_of


def prepare_inputs(data_dir: str | Path = "data",
                   *, knn_override: int | None = None) -> tuple[M1Inputs, VaultContext]:
    d = Path(data_dir)
    par = _Params(_read(d, "parametres.csv", ["cle", "valeur"]))

    points = _read(d, "points.csv", ["point_id", "type_point", "zone_id",
                                     "zone_cueillette_id", "lat", "lon"])
    produits = _read(d, "produits.csv", ["produit_id", "categorie", "stockable",
                                         "duree_vie_semaines", "cout_stockage_dt_kg_semaine",
                                         "coef_volume"])
    offres = _read(d, "offres.csv", ["productrice_id", "produit_id", "semaine", "kg_declares"])
    quotas = _read(d, "quotas.csv", ["zone_cueillette_id", "produit_id", "semaine", "quota_kg"])
    dem_base = _read(d, "demande_base.csv", ["zone_id", "produit_id", "semaine", "kg"])
    grp = _read(d, "commandes_groupees.csv", ["client_id", "produit_id", "quantite_kg",
                                              "semaine"])
    sites = _read(d, "sites_hubs.csv", OUTPUT_COLUMNS["hubs.csv"] + [
        "capex_dt", "opex_fixe_dt_an", "pente_p90_pct", "eau", "distance_oued_m",
        "occupation_sol_exclue", "zone_protegee", "distance_route_m", "batiment_verifie"])
    flotte = _read(d, "flotte.csv", ["type_vehicule", "capacite_kg", "poids_vide_kg",
                                     "cout_fixe_dt", "cout_km_dt"])
    mat_cols = ["from_id", "to_id", "type_vehicule", "km", "minutes", "montee_m", "accessible"]
    matrices = _read(d, "matrices.csv", mat_cols)
    scen = _read(d, "scenarios_M1.csv", ["scenario_id", "probabilite", "facteur_demande"])
    scen_off = _read(d, "scenarios_offre_M1.csv", ["scenario_id", "zone_cueillette_id",
                                                   "produit_id", "facteur_offre"])
    scen_hubs = _read(d, "scenarios_hubs_M1.csv", ["scenario_id", "hub_id", "disponible"])
    scen_mat = _read(d, "matrices_scenarios_M1.csv", mat_cols + ["scenario_id"],
                     required=False)
    recalage = _read(d, "recalage_M1.csv", ["hub_id", "facteur"], required=False)

    notes: list[str] = []

    # --- coverage thresholds: not implemented by the model -----------------
    for key in ("seuil_couverture_offre", "seuil_couverture_demande"):
        if (par.opt(key) or 0.0) > 0:
            raise ValidationError(
                f"M1: `{key}` > 0 but the existing model has no coverage constraint "
                "(vault 3.6); set it to 0 or extend model.py first")

    # --- sets ----------------------------------------------------------------
    scenarios = list(scen["scenario_id"])
    if BASE_SCENARIO not in scenarios:
        raise ValidationError("M1: scenarios_M1.csv must contain the base scenario S0")
    # model.baseline_scenario() is scenarios[0]: put S0 first.
    scenarios = [BASE_SCENARIO] + [s for s in scenarios if s != BASE_SCENARIO]
    prob = {r.scenario_id: _num(r.probabilite) for r in scen.itertuples(index=False)}
    zeta = {r.scenario_id: _num(r.facteur_demande) for r in scen.itertuples(index=False)}

    weeks = sorted({int(_num(w)) for w in offres["semaine"]})
    week_set = set(weeks)
    n_weeks = len(weeks)

    prod_rows = {r.produit_id: r for r in produits.itertuples(index=False)}
    categorie = {p: r.categorie for p, r in prod_rows.items()}
    stockable = {p: _num(r.stockable) == 1 for p, r in prod_rows.items()}

    prods_pts = points[points["type_point"] == "productrice"]
    hub_pts = points[points["type_point"] == "hub"]
    client_pts = points[points["type_point"] == "client"]
    zc_of = dict(zip(prods_pts["point_id"], prods_pts["zone_cueillette_id"]))
    zone_of_client = dict(zip(client_pts["point_id"], client_pts["zone_id"]))

    unknown = sorted(set(offres["productrice_id"]) - set(zc_of))
    if unknown:
        raise ValidationError(f"M1: productrices of offres.csv missing from points.csv: "
                              f"{unknown[:10]}")

    products = sorted(set(offres["produit_id"]) | set(dem_base["produit_id"])
                      | set(grp["produit_id"]))
    bad = [p for p in products if p not in prod_rows]
    if bad:
        raise ValidationError(f"M1: products missing from produits.csv: {bad}")

    # --- P1 supply -----------------------------------------------------------
    O: dict[tuple[str, str, int], float] = {}
    for r in offres.itertuples(index=False):
        k = (r.productrice_id, r.produit_id, int(_num(r.semaine)))
        O[k] = O.get(k, 0.0) + _num(r.kg_declares)
    phi_off = {(r.scenario_id, r.zone_cueillette_id, r.produit_id): _num(r.facteur_offre)
               for r in scen_off.itertuples(index=False)}
    quota = {(r.zone_cueillette_id, r.produit_id, int(_num(r.semaine))): _num(r.quota_kg)
             for r in quotas.itertuples(index=False)}

    total_offer: dict[str, float] = {}
    for (i, _p, _t), v in O.items():
        total_offer[i] = total_offer.get(i, 0.0) + v
    # vault 2.2: one point = one productrice unless rayon_agregation_m > 0
    block_of = _blocks(prods_pts, total_offer, par.opt("rayon_agregation_m") or 0.0)
    productrices = sorted(block_of)
    blocks = sorted(set(block_of.values()))

    sup_i: dict[tuple[str, str, str, int], float] = {}   # (s, productrice, p, t)
    for s in scenarios:
        o_tilde: dict[tuple[str, str, int], float] = {}
        for (i, p, t), v in O.items():
            o_tilde[(i, p, t)] = v * phi_off.get((s, zc_of[i], p), 1.0)
        # quota cap per (zone_cueillette, t) on quota products (e6 = same ratio rule)
        groups: dict[tuple[str, int], dict[str, float]] = {}
        for (i, p, t), v in o_tilde.items():
            if categorie[p] in QUOTA_CATEGORIES:
                if zc_of[i] == "":
                    raise ValidationError(f"M1: productrice {i} offers quota product {p} "
                                          "but has no zone_cueillette_id")
                groups.setdefault((zc_of[i], t), {})[f"{i}|{p}"] = v
            else:
                sup_i[(s, i, p, t)] = v
        for (f, t), s_hat in groups.items():
            members = sorted({k.split("|", 1)[0] for k in s_hat})
            prods_f = {k.split("|", 1)[1] for k in s_hat}
            q_fp = {p: quota.get((f, p, t), 0.0) for p in prods_f}  # absent = 0 kg
            for key, v in e6_scenario_supply(s_hat, q_fp, members).items():
                if key in s_hat:
                    i, p = key.split("|", 1)
                    sup_i[(s, i, p, t)] = v

    sup: dict[tuple[str, str, str, int], float] = {}
    for (s, i, p, t), v in sup_i.items():
        if v > 0:
            k = (s, block_of[i], p, t)
            sup[k] = sup.get(k, 0.0) + v
    S_tot = {(s, b): 0.0 for s in scenarios for b in blocks}
    for (s, b, _p, _t), v in sup.items():
        S_tot[(s, b)] += v

    cats_b: dict[str, set[str]] = {b: set() for b in blocks}
    for (i, p, _t), v in O.items():
        if v > 0:
            cats_b[block_of[i]].add(categorie[p])

    # --- P1 demand -----------------------------------------------------------
    base: dict[tuple[str, str, int], float] = {}
    for r in dem_base.itertuples(index=False):
        t = int(_num(r.semaine))
        if t in week_set:
            k = (r.zone_id, r.produit_id, t)
            base[k] = base.get(k, 0.0) + _num(r.kg)
    G_grp: dict[tuple[str, str, int], float] = {}
    for r in grp.itertuples(index=False):
        t = int(_num(r.semaine))
        if t not in week_set:
            continue
        if r.client_id not in zone_of_client:
            raise ValidationError(f"M1: client {r.client_id} of commandes_groupees.csv "
                                  "is not a client of points.csv")
        k = (zone_of_client[r.client_id], r.produit_id, t)
        G_grp[k] = G_grp.get(k, 0.0) + _num(r.quantite_kg)
    zones = sorted(set(client_pts["zone_id"]) | {k[0] for k in base} | {k[0] for k in G_grp})
    zones = [z for z in zones if z != ""]
    dem: dict[tuple[str, str, str, int], float] = {}
    for s in scenarios:
        for (z, p, t), v in base.items():
            dem[(s, z, p, t)] = dem.get((s, z, p, t), 0.0) + zeta[s] * v
        for (z, p, t), v in G_grp.items():
            dem[(s, z, p, t)] = dem.get((s, z, p, t), 0.0) + v
    cats_z: dict[str, set[str]] = {z: set() for z in zones}
    for (z, p, _t), v in list(base.items()) + list(G_grp.items()):
        if v > 0:
            cats_z[z].add(categorie[p])
    clients_of: dict[str, list[str]] = {z: [] for z in zones}
    for c, z in zone_of_client.items():
        if z in clients_of:
            clients_of[z].append(c)
    for z in zones:
        if not clients_of[z]:
            raise ValidationError(
                f"M1: zone {z} has demand but no client in points.csv; the delivery cost "
                "tau_del (P2: mean over the zone's clients) is undefined")

    # --- P2 vehicles and costs ----------------------------------------------
    veh = {}
    for v in VEHICLE_TYPES:
        rows = flotte[flotte["type_vehicule"] == v]
        if len(rows):
            veh[v] = tuple(rows[c].map(_num).mean() for c in
                           ("capacite_kg", "poids_vide_kg", "cout_fixe_dt", "cout_km_dt"))
    if not veh:
        raise ValidationError("M1: flotte.csv has no `camionnette` or `4x4` vehicle")
    n_trip = par.get("n_trajets_jour_M1")
    wage = par.get("salaire_chauffeur_dt_h")
    lf = par.get("taux_remplissage_M1")
    pgb = par.get("prix_gasoil_dt_l") * par.get("beta_l_kg_m")

    base_mat = _load_matrix(matrices)
    mats: dict[str, dict] = {}
    for s in scenarios:
        rows = scen_mat[scen_mat["scenario_id"] == s] if scen_mat is not None else None
        mats[s] = _load_matrix(rows) if rows is not None and len(rows) else base_mat

    def trip_per_kg(mat, v, o, dest, loaded_out: bool) -> float | None:
        a, b = mat.get((o, dest, v)), mat.get((dest, o, v))
        if a is None or b is None or not (a.accessible and b.accessible):
            return None
        Qv, Wv, Fv, kv = veh[v]
        seg_out = kv * a.km + pgb * Wv * a.climb + (pgb * lf * Qv * a.climb if loaded_out else 0.0)
        seg_back = kv * b.km + pgb * Wv * b.climb + (0.0 if loaded_out else pgb * lf * Qv * b.climb)
        fn = e14_delivery_cost_per_kg if loaded_out else e12_collection_cost_per_kg
        return fn(Fv, n_trip, seg_out, seg_back, wage, a.minutes / 60.0, b.minutes / 60.0, Qv, lf)

    # --- P3 sites --------------------------------------------------------------
    crf = e18_crf(par.get("taux_actualisation"), int(par.get("duree_amortissement_ans")))
    allow_new = par.get("autoriser_construction_neuve") == 1
    g_max, d_oued_min = par.get("pente_max_pct"), par.get("distance_oued_min_m")
    d_road_max = par.get("distance_route_max_m")
    site_list: list[tuple[str, str]] = []
    sites_rows: dict[tuple[str, str], dict] = {}
    f_cost, capex, Q_in, G = {}, {}, {}, {}
    for r in sites.to_dict("records"):
        opt = r["option_construction"]
        ok = e17_feasible(
            g_h=_num(r["pente_p90_pct"]), g_max=g_max, water_ok=_num(r["eau"]) == 0,
            d_oued_m=_num(r["distance_oued_m"]), d_flood_m=d_oued_min,
            land_cover="exclue" if _num(r["occupation_sol_exclue"]) == 1 else "",
            forbidden_classes={"exclue"}, protected=_num(r["zone_protegee"]) == 1,
            d_road_m=_num(r["distance_route_m"]), d_road_max_m=d_road_max,
            build_option="new" if opt.startswith("neuf") else opt,
            existing_building_area_m2=_num(r["batiment_verifie"]), min_retrofit_area_m2=1.0,
            allow_new_build=allow_new)
        if not ok:
            continue
        key = (r["hub_id"], opt)
        site_list.append(key)
        sites_rows[key] = r
        capex[key] = _num(r["capex_dt"])
        f_cost[key] = e18_annualized(capex[key], crf, _num(r["opex_fixe_dt_an"])) * n_weeks / 52.0
        Q_in[key] = _num(r["capacite_traitement_kg_semaine"])
        G[key] = _num(r["capacite_stockage_kg"])
    if not site_list:
        raise ValidationError("M1: no admissible (site, option) after the P3 filters")
    hubs = sorted({h for h, _ in site_list})
    # A site accepts a category only if every admissible option accepts it, so the
    # guarantee holds whatever option the model picks (y is per option, x per site).
    accepts = {h: {c for c in CATEGORIES
                   if all(_num(sites_rows[k][f"accepte_{c}"]) == 1 for k in site_list if k[0] == h)}
               for h in hubs}

    disp = {(r.scenario_id, r.hub_id): _num(r.disponible) == 1
            for r in scen_hubs.itertuples(index=False)}
    hub_available = {(s, h): disp.get((s, h), True) for s in scenarios for h in hubs}

    rec = {}
    if recalage is not None and len(recalage):
        tol = par.get("tolerance_recalage_M1")
        rec = {r.hub_id: _num(r.facteur) for r in recalage.itertuples(index=False)
               if abs(_num(r.facteur) - 1.0) > tol}
        notes.append(f"recalage_M1.csv applied to {sorted(rec)}")

    # --- P2 + P4 arcs ------------------------------------------------------------
    L_max = par.get("distance_max_rattachement_km")
    T_fresh_h = par.get("temps_max_frais_min") / 60.0
    knn = knn_override or int(par.get("k_hubs_candidats"))
    tau_col, tau_del = {}, {}
    best_vehicle: dict[tuple[str, str, str], str] = {}
    allowed_b: dict[tuple[str, str], list[str]] = {}
    allowed_k: dict[tuple[str, str], list[str]] = {}
    for s in scenarios:
        mat = mats[s]
        for b in blocks:
            compat = {h for h in hubs if cats_b[b] <= accepts[h]}
            tau_b, km_b, h_b, road = {}, {}, {}, {}
            for h in hubs:
                best = None
                for v in veh:
                    c = trip_per_kg(mat, v, h, b, loaded_out=False)
                    if c is not None and (best is None or c < best[0]):
                        best = (c, v)
                road[(b, h)] = best is not None
                if best is None:
                    continue
                c, v = best
                c *= rec.get(h, 1.0)
                tau_col[(s, b, h)] = c
                best_vehicle[(s, b, h)] = v
                arc = mat[(b, h, v)]
                tau_b[(b, h)], km_b[(b, h)], h_b[(b, h)] = c, arc.km, arc.minutes / 60.0
            avail = {h: hub_available[(s, h)] and h in compat for h in hubs}
            arcs = e19_feasible_arcs(tau_b, km_b, h_b, L_max_km=L_max,
                                     T_max_fresh_h=T_fresh_h, fresh="frais" in cats_b[b],
                                     hub_available=avail, road_available=road, knn=knn)
            cand = arcs.get(b, [])
            if not cand and s == BASE_SCENARIO:
                fall = sorted((tau_b[(b, h)], h) for h in hubs
                              if avail[h] and road[(b, h)])
                if not fall:
                    raise ValidationError(f"M1: block {b} has no compatible, accessible, "
                                          "available hub in S0")
                cand = [fall[0][1]]
                notes.append(f"S0 fallback (no L_max/T_frais) for block {b} -> {cand[0]}")
            if cand:
                allowed_b[(s, b)] = cand
        for z in zones:
            for h in hubs:
                costs = []
                for c in clients_of[z]:
                    best = [x for x in (trip_per_kg(mat, v, h, c, loaded_out=True) for v in veh)
                            if x is not None]
                    if not best:
                        costs = None
                        break
                    costs.append(min(best))
                if costs is not None:
                    tau_del[(s, h, z)] = sum(costs) / len(costs)
            cand = [h for h in hubs if (s, h, z) in tau_del and hub_available[(s, h)]
                    and cats_z[z] <= accepts[h]]
            if not cand and s == BASE_SCENARIO:
                raise ValidationError(f"M1: zone {z} has no compatible, accessible, "
                                      "available hub in S0")
            if cand:
                allowed_k[(s, z)] = cand

    # --- products ------------------------------------------------------------------
    pen_unmet = par.get("penalite_non_servi_dt_kg")
    delta, eta, vol, phi = {}, {}, {}, {}
    for p in products:
        r = prod_rows[p]
        eta[p] = _num(r.cout_stockage_dt_kg_semaine)
        vol[p] = _num(r.coef_volume)
        phi[p] = pen_unmet
        if stockable[p]:
            life = _num(r.duree_vie_semaines)
            if life <= 1:
                raise ValidationError(
                    f"M1: product {p} is stockable with duree_vie_semaines={life}; the model "
                    "needs delta_p = 1/duree_vie_semaines < 1")
            delta[p] = 1.0 / life
        else:
            # Stock of a non-stockable product is fixed to 0 after the model is built,
            # so its decay rate never enters a constraint; 0 only satisfies validate().
            delta[p] = 0.0

    site_xy = {r.point_id: (_num(r.lon), _num(r.lat))
               for r in hub_pts.itertuples(index=False) if r.lat != "" and r.lon != ""}
    d_min = par.get("distance_min_hubs_km")
    if d_min > 0:
        missing = [h for h in hubs if h not in site_xy]
        if missing:
            raise ValidationError(f"M1: distance_min_hubs_km > 0 but hubs {missing} have "
                                  "no lat/lon in points.csv")

    inp = M1Inputs(
        blocks=blocks, products=products, periods=weeks, scenarios=scenarios, zones=zones,
        sites=site_list, sup=sup, S_tot=S_tot, dem=dem, tau_col=tau_col, tau_del=tau_del,
        allowed_hubs_b=allowed_b, allowed_hubs_k=allowed_k,
        post_eligible={}, post_cost={},  # La Poste from the productrice: disabled
        f=f_cost, Q_in=Q_in, G=G, vol_p=vol, capex=capex, hub_available=hub_available,
        c_hand=par.get("cout_manutention_hub_dt_kg"),
        psi_sup=par.get("penalite_offre_non_collectee_dt_kg"),
        phi_p=phi, eta_p=eta, delta_p=delta, prob=prob,
        budget=par.get("budget_investissement_dt"), h_max=int(par.get("n_max_hubs")),
        v_min=par.get("volume_min_hub_kg"), d_min_km=d_min, site_xy=site_xy,
        allow_new_build=allow_new, meta={"source": str(d), "notes": notes},
    )

    code = int(par.opt("variante_risque_M1") or 0)
    if code not in VARIANTS:
        raise ValidationError(f"M1: variante_risque_M1 must be 0, 1 or 2, got {code}")
    ctx = VaultContext(
        scenarios=scenarios, weeks=weeks, productrices=productrices, block_of=block_of,
        zones=zones, sites_rows=sites_rows, stockable=stockable, best_vehicle=best_vehicle,
        matrices=mats, variant=VARIANTS[code],
        cvar_alpha=par.get("niveau_cvar") if code == 2 else 0.9,
        lambda_risk=par.get("poids_risque") if code == 2 else 0.5,
        mip_gap=par.opt("mip_gap"), time_limit_s=par.opt("time_limit_s"), notes=notes)
    return inp, ctx


# ---------------------------------------------------------------------------
# Solving (model.py unchanged; only variable bounds are fixed after the build)
# ---------------------------------------------------------------------------
def _solve(inp: M1Inputs, ctx: VaultContext, *, variant: str, quiet: bool) -> dict:
    m, vd = build_m1_model(inp, variant=variant, cvar_alpha=ctx.cvar_alpha,
                           lambda_risk=ctx.lambda_risk)
    if BASE_SCENARIO in inp.scenarios:
        for b in inp.blocks:
            vd["u"][BASE_SCENARIO, b].UB = 0.0
        for z in inp.zones:
            vd["zbar"][BASE_SCENARIO, z].UB = 0.0
    for (s, h, p, t), var in vd["I"].items():
        if not ctx.stockable[p]:
            var.UB = 0.0
    m.update()
    configure_model(m, name="M1", mip_gap=ctx.mip_gap, time_limit_s=ctx.time_limit_s,
                    quiet=quiet)
    report = solve_and_report(m)
    report["variant"] = variant
    if report["sol_count"] <= 0:
        report["solution"] = None
        try:
            m.computeIIS()
            report["iis"] = [c.ConstrName for c in m.getConstrs() if c.IISConstr]
            report["iis_bounds"] = [v.VarName for v in m.getVars() if v.IISUB or v.IISLB]
        except Exception as exc:  # pragma: no cover - status-dependent
            report["iis_error"] = str(exc)
        return report
    sol = extract_solution(inp, vd)
    check = objective_from_solution(inp, sol)
    sol["math_check"] = check
    sol["cost_components"] = check["components"]
    sol["expected_total_tnd"] = check["expected_total_tnd"]
    if variant == "expected":
        check_objective_tolerance(check["expected_total_tnd"], report["obj"])
    report["solution"] = sol
    report["kpis"] = sol["kpis"]
    return report


def _restrict(inp: M1Inputs, s: str) -> M1Inputs:
    """Same data, scenario s only (probability 1): for the regret KPI."""
    keep = lambda dct: {k: v for k, v in dct.items() if k[0] == s}  # noqa: E731
    return replace(inp, scenarios=[s], prob={s: 1.0}, sup=keep(inp.sup), S_tot=keep(inp.S_tot),
                   dem=keep(inp.dem), tau_col=keep(inp.tau_col), tau_del=keep(inp.tau_del),
                   allowed_hubs_b=keep(inp.allowed_hubs_b),
                   allowed_hubs_k=keep(inp.allowed_hubs_k),
                   hub_available=keep(inp.hub_available))


# ---------------------------------------------------------------------------
# Outputs
# ---------------------------------------------------------------------------
def _quantile(values: list[float], q: float) -> float:
    return float(pd.Series(values, dtype="float64").quantile(q)) if values else 0.0


def _kpis(inp: M1Inputs, ctx: VaultContext, rep: dict, solo: dict[str, float | None]) -> list:
    sol = rep["solution"]
    s0 = BASE_SCENARIO
    comps = sol["cost_components"]
    fix = sol["math_check"]["fix"]
    expected_R = sum(inp.prob[s] * comps[s]["R_s"] for s in inp.scenarios)
    rows = []

    def add(ind, val, unit="", elem=""):
        rows.append({"semaine": "", "indicateur": ind, "element_id": elem,
                     "valeur": val, "unite": unit})

    add("cout_total_dt", fix + expected_R, "DT")
    add("cout_fixe_dt", fix, "DT")
    add("cout_attendu_scenarios_dt", expected_R, "DT")
    for s in inp.scenarios:
        cost_s = fix + comps[s]["R_s"]
        add("cout_scenario_dt", cost_s, "DT", s)
        if solo.get(s) is not None:
            add("regret_scenario_dt", cost_s - solo[s], "DT", s)
    open_sites = {(h["hub_id"], h["build_option"]) for h in sol["hubs_open"]}
    add("nb_hubs", len(open_sites))
    add("couverture_offre", sol["kpis"]["supply_coverage"], "0–1")
    add("couverture_demande", sol["kpis"]["demand_coverage"], "0–1")

    hub_of_block = {r["block_id"]: r["hub_id"] for r in sol["block_assignment"]
                    if r["scenario_id"] == s0}
    km, minutes = [], []
    for i in ctx.productrices:
        b, h = ctx.block_of[i], hub_of_block[ctx.block_of[i]]
        v = ctx.best_vehicle[(s0, b, h)]
        arc = ctx.matrices[s0].get((i, h, v))
        if arc is not None:
            km.append(arc.km)
            minutes.append(arc.minutes)
    add("km_moyen_productrice_hub", sum(km) / len(km) if km else 0.0, "km")
    add("temps_p90_productrice_hub_min", _quantile(minutes, 0.9), "minutes")

    flows = {(r["hub_id"], r["product_id"], r["m1_period_id"]): r for r in sol["flows"]
             if r["scenario_id"] == s0}
    for (h, opt) in sorted(open_sites):
        blocks_h = [b for b, hb in hub_of_block.items() if hb == h]
        inflow = [sum(inp.sup.get((s0, b, p, t), 0.0) for b in blocks_h for p in inp.products)
                  for t in inp.periods]
        cap = inp.Q_in[h, opt]
        add("utilisation_traitement", max(inflow) / cap if cap > 0 else 0.0, "0–1", h)
        stock = [sum(inp.vol_p[p] * flows[(h, p, t)]["inventory_kg"] for p in inp.products)
                 for t in inp.periods]
        g = inp.G[h, opt]
        add("utilisation_stockage", max(stock) / g if g > 0 else 0.0, "0–1", h)

    delivered = sum(inp.prob[r["scenario_id"]] * r["dispatched_kg"] for r in sol["flows"])
    add("cout_par_kg_livre", (fix + expected_R) / delivered if delivered > 0 else 0.0, "DT/kg")

    for (h, _opt) in sorted(open_sites):
        blocks_h = [b for b, hb in hub_of_block.items() if hb == h]
        w = [inp.S_tot.get((s0, b), 0.0) for b in blocks_h]
        tau = [inp.tau_col[(s0, b, h)] for b in blocks_h]
        if sum(w) > 0:
            val = sum(a * c for a, c in zip(w, tau)) / sum(w)
        else:
            val = sum(tau) / len(tau) if tau else 0.0
        add("cout_collecte_estime_kg", val, "DT/kg", h)

    add("objectif", rep["obj"], "DT")
    add("borne", rep["bound"], "DT")
    add("mip_gap", rep["mip_gap"])
    add("temps_calcul_s", rep["runtime_s"], "s")
    return rows


def write_outputs(inp: M1Inputs, ctx: VaultContext, rep: dict, solo: dict,
                  data_dir: str | Path) -> dict[str, str]:
    d = Path(data_dir)
    sol = rep["solution"]
    s0 = BASE_SCENARIO
    open_sites = sorted({(h["hub_id"], h["build_option"]) for h in sol["hubs_open"]})
    hubs_df = pd.DataFrame([{c: ctx.sites_rows[k][c] for c in OUTPUT_COLUMNS["hubs.csv"]}
                            for k in open_sites], columns=OUTPUT_COLUMNS["hubs.csv"])

    hub_of_block = {(r["scenario_id"], r["block_id"]): r["hub_id"]
                    for r in sol["block_assignment"]}
    hub_of_zone = {(r["scenario_id"], r["zone_id"]): r["hub_id"] for r in sol["zone_assignment"]}
    clean = lambda h: "" if h in ("UNSERVED", "POST") else h  # noqa: E731

    prod_df = pd.DataFrame([{"productrice_id": i, "hub_id": hub_of_block[(s0, ctx.block_of[i])]}
                            for i in ctx.productrices],
                           columns=OUTPUT_COLUMNS["affectation_productrices.csv"])
    zone_df = pd.DataFrame([{"zone_id": z, "hub_id": hub_of_zone[(s0, z)]} for z in ctx.zones],
                           columns=OUTPUT_COLUMNS["affectation_zones.csv"])
    scen_rows = []
    for s in ctx.scenarios:
        if s == s0:
            continue
        for i in ctx.productrices:
            scen_rows.append({"scenario_id": s, "type_element": "productrice", "element_id": i,
                              "hub_id": clean(hub_of_block[(s, ctx.block_of[i])])})
        for z in ctx.zones:
            scen_rows.append({"scenario_id": s, "type_element": "zone", "element_id": z,
                              "hub_id": clean(hub_of_zone[(s, z)])})
    scen_df = pd.DataFrame(scen_rows, columns=OUTPUT_COLUMNS["affectation_scenarios_M1.csv"])
    kpi_df = pd.DataFrame(_kpis(inp, ctx, rep, solo), columns=OUTPUT_COLUMNS["kpi_M1.csv"])

    written = {}
    for name, df in (("hubs.csv", hubs_df), ("affectation_productrices.csv", prod_df),
                     ("affectation_zones.csv", zone_df),
                     ("affectation_scenarios_M1.csv", scen_df), ("kpi_M1.csv", kpi_df)):
        path = d / name
        df.to_csv(path, index=False, encoding="utf-8")
        written[name] = str(path)
    return written


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------
def run_M1(data_dir: str = "data", *, quiet: bool = True) -> dict:
    """Read the vault files in ``data_dir``, solve M1, write its outputs there.

    Returns the solver report (status, obj, bound, gap, runtime, solution, kpis),
    plus ``written`` (output paths), ``inputs`` (the M1Inputs) and ``notes``.
    """
    inp, ctx = prepare_inputs(data_dir)
    rep = _solve(inp, ctx, variant=ctx.variant, quiet=quiet)
    if rep["solution"] is None:
        # k_hubs_candidats sparsification can cut the only feasible arc set
        # (maths §14 rule 6: heuristics must be checked against the unfiltered
        # model). Retry once with all candidate arcs before declaring infeasible.
        inp2, ctx2 = prepare_inputs(data_dir, knn_override=10 ** 9)
        rep2 = _solve(inp2, ctx2, variant=ctx.variant, quiet=quiet)
        if rep2["solution"] is not None:
            ctx2.notes.append("infeasible with k_hubs_candidats sparsification; "
                              "resolved with all candidate arcs (unfiltered)")
            inp, ctx, rep = inp2, ctx2, rep2
    rep["inputs"] = inp
    rep["notes"] = ctx.notes
    if rep["solution"] is None:
        raise RuntimeError(f"M1: no solution ({rep['status_name']}); IIS: {rep.get('iis')}"
                           f" bounds: {rep.get('iis_bounds')}")
    solo: dict[str, float | None] = {}
    for s in inp.scenarios:
        r = _solve(_restrict(inp, s), ctx, variant="expected", quiet=quiet)
        solo[s] = r["obj"] if r["sol_count"] > 0 else None
        if solo[s] is None:
            ctx.notes.append(f"regret_scenario_dt skipped for {s}: {r['status_name']}")
    rep["written"] = write_outputs(inp, ctx, rep, solo, data_dir)
    return rep
