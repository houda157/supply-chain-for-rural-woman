"""M1 vault adapter on a hand-written mini data set in the vault CSV format.

3 sites (H01 with two options), 6 productrices, 2 zones, 2 products (frais, fini),
4 weeks, scenarios S0 and S1, one camionnette per site.
"""

import csv
import math

import pandas as pd
import pytest

from projetro.common.gurobi_utils import gurobi_available
from projetro.m1.model import objective_from_solution
from projetro.m1.vault_io import OUTPUT_COLUMNS, run_M1

pytestmark = pytest.mark.skipif(not gurobi_available(), reason="gurobipy unavailable")

WEEKS = [1, 2, 3, 4]
HUBS = {"H01": (36.00, 9.00), "H02": (36.10, 9.10), "H03": (36.20, 9.20)}
PRODUCTRICES = {  # id: (lat, lon, zone_id, zone_cueillette_id, produit)
    "P001": (36.01, 9.01, "Z01", "F01", "PR01"),
    "P002": (36.02, 9.00, "Z01", "F01", "PR01"),
    "P003": (36.00, 9.02, "Z01", "F01", "PR01"),
    "P004": (36.11, 9.10, "Z02", "F02", "PR02"),
    "P005": (36.12, 9.11, "Z02", "F02", "PR02"),
    "P006": (36.21, 9.19, "Z02", "F02", "PR02"),
}
CLIENTS = {"C0001": (36.01, 9.00, "Z01"), "C0002": (36.02, 9.01, "Z01"),
           "C0003": (36.19, 9.20, "Z02")}
PARAMS = {
    "rayon_agregation_m": 0, "n_max_hubs": 2, "budget_investissement_dt": 200000,
    "taux_actualisation": 0.08, "duree_amortissement_ans": 10,
    "autoriser_construction_neuve": 1, "pente_max_pct": 15, "distance_oued_min_m": 100,
    "distance_route_max_m": 2000, "volume_min_hub_kg": 0, "distance_min_hubs_km": 0,
    "distance_max_rattachement_km": 100, "temps_max_frais_min": 120, "k_hubs_candidats": 3,
    "n_trajets_jour_M1": 2, "salaire_chauffeur_dt_h": 5, "taux_remplissage_M1": 0.8,
    "prix_gasoil_dt_l": 2, "beta_l_kg_m": 0.00001, "cout_manutention_hub_dt_kg": 0.05,
    "penalite_offre_non_collectee_dt_kg": 5, "penalite_non_servi_dt_kg": 10,
    "variante_risque_M1": 0, "niveau_cvar": 0.9, "poids_risque": 0.5,
    "seuil_couverture_offre": 0, "seuil_couverture_demande": 0,
    "tolerance_recalage_M1": 0.15, "time_limit_s": 60, "mip_gap": 0,
}


def _write(path, rows, columns):
    pd.DataFrame(rows, columns=columns).to_csv(path, index=False, encoding="utf-8")


def _km(a, b):
    (la1, lo1), (la2, lo2) = a, b
    dx = (lo2 - lo1) * 111.32 * math.cos(math.radians(36.1))
    dy = (la2 - la1) * 110.54
    return 1.3 * math.hypot(dx, dy)


def _make_data(d):
    pts = []
    for h, (la, lo) in HUBS.items():
        pts.append([h, "hub", "", h, la, lo, "", "", 480, 1080, 0, "1;2;3;4;5;6"])
    for p, (la, lo, z, f, _pr) in PRODUCTRICES.items():
        pts.append([p, "productrice", "", p, la, lo, z, f, 480, 720, 10, "1;3;5"])
    for c, (la, lo, z) in CLIENTS.items():
        pts.append([c, "client", "particulier", c, la, lo, z, "", 480, 1080, 5, "1;2;3;4;5;6"])
    _write(d / "points.csv", pts,
           ["point_id", "type_point", "sous_type", "nom", "lat", "lon", "zone_id",
            "zone_cueillette_id", "fenetre_debut_min", "fenetre_fin_min",
            "temps_service_min", "jours_disponibles"])
    _write(d / "produits.csv",
           [["PR01", "thym frais", "frais", 1, 0, 1, 0, 0.1, 5, 0, 24, 12, 1],
            ["PR02", "miel", "fini", 1, 1, 26, 0, 0.02, 30, 10, "", 40, 1.2]],
           ["produit_id", "nom", "categorie", "kg_par_unite", "stockable",
            "duree_vie_semaines", "taux_perte_reception", "cout_stockage_dt_kg_semaine",
            "valeur_perte_dt_kg", "stock_securite_kg", "delai_max_frais_h",
            "prix_catalogue_dt_kg", "coef_volume"])
    off = []
    for p, (*_x, pr) in PRODUCTRICES.items():
        for t in WEEKS:
            off.append([p, pr, t, 20 if pr == "PR01" else 30])
    _write(d / "offres.csv", off, ["productrice_id", "produit_id", "semaine", "kg_declares"])
    _write(d / "quotas.csv", [["F01", "PR01", t, 45 if t == 3 else 100] for t in WEEKS],
           ["zone_cueillette_id", "produit_id", "semaine", "quota_kg"])
    dem = []
    for t in WEEKS:
        dem += [["Z01", "PR01", t, 80], ["Z01", "PR02", t, 20], ["Z02", "PR02", t, 40]]
    _write(d / "demande_base.csv", dem, ["zone_id", "produit_id", "semaine", "kg"])
    _write(d / "commandes_groupees.csv", [["GRP001", "C0003", "PR02", 50, 2, 3, 1]],
           ["commande_id", "client_id", "produit_id", "quantite_kg", "semaine",
            "delai_max_jours", "grade_min"])
    sh_cols = ["hub_id", "option_construction", "capex_dt", "opex_fixe_dt_an",
               "capacite_stockage_kg", "capacite_traitement_kg_semaine", "accepte_frais",
               "accepte_seche", "accepte_fini", "cout_fixe_transfert_dt", "pente_p90_pct",
               "eau", "distance_oued_m", "occupation_sol_exclue", "zone_protegee",
               "distance_route_m", "batiment_verifie"]
    _write(d / "sites_hubs.csv",
           [["H01", "retrofit", 20000, 2000, 2000, 300, 1, 1, 1, 15, 5, 0, 500, 0, 0, 200, 1],
            ["H01", "neuf_petit", 50000, 3000, 5000, 600, 1, 1, 1, 15, 5, 0, 500, 0, 0, 200, 1],
            ["H02", "retrofit", 30000, 2500, 3000, 400, 0, 1, 1, 20, 8, 0, 800, 0, 0, 300, 1],
            ["H03", "neuf_petit", 40000, 2500, 3000, 400, 1, 1, 1, 25, 3, 0, 900, 0, 0, 100, 0]],
           sh_cols)
    _write(d / "flotte.csv",
           [[f"V0{i}", h, "camionnette", 1000, 1500, 80, 0.5, 360, 1080, 1]
            for i, h in enumerate(HUBS, start=1)],
           ["vehicule_id", "hub_id", "type_vehicule", "capacite_kg", "poids_vide_kg",
            "cout_fixe_dt", "cout_km_dt", "heure_debut_min", "heure_fin_min", "disponible"])
    coords = {**HUBS, **{p: v[:2] for p, v in PRODUCTRICES.items()},
              **{c: v[:2] for c, v in CLIENTS.items()}}
    mat_cols = ["from_id", "to_id", "type_vehicule", "km", "minutes", "montee_m",
                "descente_m", "accessible"]
    mat, mat_s1 = [], []
    for a, ca in coords.items():
        for b, cb in coords.items():
            if a == b:
                continue
            km = _km(ca, cb)
            climb = max(0.0, (cb[0] - ca[0]) * 1000)
            mat.append([a, b, "camionnette", round(km, 3), round(1.5 * km, 3),
                        round(climb, 1), round(max(0.0, -(cb[0] - ca[0]) * 1000), 1), 1])
            mat_s1.append(["S1", a, b, "camionnette", round(1.2 * km, 3),
                           round(1.8 * km, 3), round(climb, 1), 0, 1])
    _write(d / "matrices.csv", mat, mat_cols)
    _write(d / "matrices_scenarios_M1.csv", mat_s1, ["scenario_id"] + mat_cols)
    _write(d / "scenarios_M1.csv", [["S0", "base", 0.7, 1.0], ["S1", "secheresse", 0.3, 1.2]],
           ["scenario_id", "nom", "probabilite", "facteur_demande"])
    _write(d / "scenarios_offre_M1.csv", [["S1", "F01", "PR01", 0.5]],
           ["scenario_id", "zone_cueillette_id", "produit_id", "facteur_offre"])
    _write(d / "scenarios_hubs_M1.csv", [["S1", "H01", 0]],
           ["scenario_id", "hub_id", "disponible"])
    _write(d / "parametres.csv", [[k, v, "", "M1"] for k, v in PARAMS.items()],
           ["cle", "valeur", "unite", "utilise_par"])


@pytest.fixture(scope="module")
def run(tmp_path_factory):
    d = tmp_path_factory.mktemp("vault_data")
    _make_data(d)
    rep = run_M1(str(d))
    return d, rep


def _read(d, name):
    return pd.read_csv(d / name, dtype=str, keep_default_na=False)


def test_output_columns_match_catalogue(run):
    d, rep = run
    assert rep["status_name"] == "OPTIMAL"
    for name, cols in OUTPUT_COLUMNS.items():
        with open(d / name, encoding="utf-8", newline="") as fh:
            assert next(csv.reader(fh)) == cols, name


def test_s0_every_productrice_and_zone_has_one_open_hub(run):
    d, _rep = run
    hubs = _read(d, "hubs.csv")
    open_hubs = set(hubs["hub_id"])
    assert len(open_hubs) == len(hubs)  # one option per open site
    prod = _read(d, "affectation_productrices.csv")
    zones = _read(d, "affectation_zones.csv")
    assert sorted(prod["productrice_id"]) == sorted(PRODUCTRICES)
    assert prod["productrice_id"].is_unique
    assert sorted(zones["zone_id"]) == ["Z01", "Z02"]
    assert zones["zone_id"].is_unique
    assert set(prod["hub_id"]) <= open_hubs
    assert set(zones["hub_id"]) <= open_hubs


def test_hub_accepts_categories(run):
    d, _rep = run
    hubs = _read(d, "hubs.csv").set_index("hub_id")
    cat = {"PR01": "frais", "PR02": "fini"}
    for r in _read(d, "affectation_productrices.csv").itertuples():
        c = cat[PRODUCTRICES[r.productrice_id][4]]
        assert hubs.loc[r.hub_id, f"accepte_{c}"] == "1"
    zone_cats = {"Z01": {"frais", "fini"}, "Z02": {"fini"}}
    for r in _read(d, "affectation_zones.csv").itertuples():
        for c in zone_cats[r.zone_id]:
            assert hubs.loc[r.hub_id, f"accepte_{c}"] == "1"


def test_no_post_assignment(run):
    d, rep = run
    inp = rep["inputs"]
    assert not any(inp.post_eligible.values())
    assert all(r["hub_id"] != "POST" for r in rep["solution"]["block_assignment"])
    scen = _read(d, "affectation_scenarios_M1.csv")
    assert set(scen["scenario_id"]) == {"S1"}
    open_hubs = set(_read(d, "hubs.csv")["hub_id"])
    assert set(scen["hub_id"]) <= open_hubs | {""}


def test_objective_recomputed_equals_objval(run):
    _d, rep = run
    recomputed = objective_from_solution(rep["inputs"], rep["solution"])["expected_total_tnd"]
    assert abs(recomputed - rep["obj"]) <= 1e-6 * max(1.0, abs(rep["obj"]))


def test_kpis_present(run):
    d, _rep = run
    kpi = _read(d, "kpi_M1.csv")
    assert (kpi["semaine"] == "").all()
    needed = {"cout_total_dt", "cout_fixe_dt", "cout_attendu_scenarios_dt", "cout_scenario_dt",
              "regret_scenario_dt", "nb_hubs", "couverture_offre", "couverture_demande",
              "km_moyen_productrice_hub", "temps_p90_productrice_hub_min",
              "utilisation_traitement", "utilisation_stockage", "cout_par_kg_livre",
              "cout_collecte_estime_kg", "objectif", "borne", "mip_gap", "temps_calcul_s"}
    assert needed <= set(kpi["indicateur"])
    open_hubs = set(_read(d, "hubs.csv")["hub_id"])
    per_hub = kpi[kpi["indicateur"] == "cout_collecte_estime_kg"]
    assert set(per_hub["element_id"]) == open_hubs
