"""
Tests de validation de M2 (section 6 de la fiche) sur de petits jeux de données
construits au format du Catalogue des fichiers.

Lancer :  python test_m2.py        (ou : pytest test_m2.py)
"""
import tempfile
from pathlib import Path

import pandas as pd

from m2_affectation import run_M2

PARAMS = {
    "s_max": 0.4, "alpha_max": 1.0, "lambda_equite_dt": 0.0, "rho_marge_offre": 1.5,
    "n_max_hubs_demande": 2, "bonus_peremption_dt_kg": 0.0, "penalite_non_servi_dt_kg": 1000.0,
    "cout_manutention_hub_dt_kg": 0.5,
}


def ecrire(d: Path, nom: str, lignes: list[dict], colonnes: list[str]):
    pd.DataFrame(lignes, columns=colonnes).to_csv(d / nom, index=False)


def construire(d: Path, productrices, commandes, stock=(), params=None, produits=None,
               hubs=None, navettes=(), zones=None, quotas=()):
    """productrices : (id, hub, cout_collecte, offre_kg, grade) pour le produit PR01.
    commandes : (id, type, zone, kg, jour, delai, grade_min).  stock : (hub, classe_age, kg)."""
    par = {**PARAMS, **(params or {})}
    ecrire(d, "parametres.csv", [{"cle": k, "valeur": v, "unite": "", "utilise_par": "M2"} for k, v in par.items()],
           ["cle", "valeur", "unite", "utilise_par"])
    produits = produits or [("PR01", "fini", 1, 3)]
    ecrire(d, "produits.csv", [{"produit_id": p, "categorie": c, "stockable": s, "duree_vie_semaines": L}
                               for p, c, s, L in produits],
           ["produit_id", "categorie", "stockable", "duree_vie_semaines"])
    hubs = hubs or ["H01"]
    ecrire(d, "hubs.csv", [{"hub_id": h, "accepte_frais": 1, "accepte_seche": 1, "accepte_fini": 1} for h in hubs],
           ["hub_id", "accepte_frais", "accepte_seche", "accepte_fini"])
    zones = zones or {"Z01": "H01", "Z02": "H01"}
    ecrire(d, "affectation_zones.csv", [{"zone_id": z, "hub_id": h} for z, h in zones.items()], ["zone_id", "hub_id"])
    ecrire(d, "affectation_productrices.csv", [{"productrice_id": i, "hub_id": h} for i, h, *_ in productrices],
           ["productrice_id", "hub_id"])
    ecrire(d, "points.csv", [{"point_id": i, "type_point": "productrice", "zone_cueillette_id": "F01"}
                             for i, *_ in productrices], ["point_id", "type_point", "zone_cueillette_id"])
    ecrire(d, "grades.csv", [{"productrice_id": i, "produit_id": "PR01", "grade": g} for i, _, _, _, g in productrices],
           ["productrice_id", "produit_id", "grade"])
    ecrire(d, "offres.csv", [{"productrice_id": i, "produit_id": "PR01", "semaine": 1, "kg_declares": o}
                             for i, _, _, o, _ in productrices],
           ["productrice_id", "produit_id", "semaine", "kg_declares"])
    ecrire(d, "quotas.csv", [{"zone_cueillette_id": f, "produit_id": p, "semaine": 1, "quota_kg": q}
                             for f, p, q in quotas], ["zone_cueillette_id", "produit_id", "semaine", "quota_kg"])
    ecrire(d, "couts_collecte.csv", [{"semaine": 1, "productrice_id": i, "hub_id": h, "cout_dt_kg": c}
                                     for i, h, c, _, _ in productrices],
           ["semaine", "productrice_id", "hub_id", "cout_dt_kg"])
    liv = {"Z01": 2.0, "Z02": 4.0}
    ecrire(d, "couts_livraison.csv", [{"semaine": 1, "hub_id": h, "zone_id": z, "cout_dt_kg": liv.get(z, 3.0)}
                                      for z, h in zones.items()], ["semaine", "hub_id", "zone_id", "cout_dt_kg"])
    ecrire(d, "couts_navette.csv", [{"semaine": 1, "hub_origine_id": a, "hub_destination_id": b,
                                     "cout_dt_kg": c, "delai_jours": dl} for a, b, c, dl in navettes],
           ["semaine", "hub_origine_id", "hub_destination_id", "cout_dt_kg", "delai_jours"])
    ecrire(d, "stock_hubs.csv", [{"semaine": 1, "hub_id": h, "produit_id": "PR01", "classe_age": a, "kg": kg}
                                 for h, a, kg in stock], ["semaine", "hub_id", "produit_id", "classe_age", "kg"])
    ecrire(d, "commandes.csv", [{"commande_id": cid, "type_commande": t, "client_id": "C0001", "zone_id": z,
                                 "produit_id": "PR01", "quantite_kg": kg, "semaine": 1, "jour_commande": j,
                                 "delai_max_jours": dl, "grade_min": g} for cid, t, z, kg, j, dl, g in commandes],
           ["commande_id", "type_commande", "client_id", "zone_id", "produit_id", "quantite_kg", "semaine",
            "jour_commande", "delai_max_jours", "grade_min"])


def run(**kw):
    d = Path(tempfile.mkdtemp())
    override = kw.pop("override", None)
    construire(d, **kw)
    return d, run_M2(1, d, params_override=override)


def kpi(res, nom, el=""):
    k = res["kpi"]
    return float(k[(k.indicateur == nom) & (k.element_id == el)].valeur.iloc[0])


BASE_PROD = [("P001", "H01", 1.0, 100, 2), ("P002", "H01", 3.0, 100, 2)]
BASE_CMD = [("CMD00001", "individuelle", "Z01", 40, 1, 2, 1), ("CMD00002", "individuelle", "Z02", 30, 1, 2, 1)]


def test_1_petit_cas_a_la_main():
    """lambda = 0 : tout chez P001 (la moins chère). Coût = 40*(1+0.5+2) + 30*(1+0.5+4) = 305."""
    _, res = run(productrices=BASE_PROD, commandes=BASE_CMD)
    assert abs(kpi(res, "cout_estime_total") - 305.0) < 1e-4
    assert set(res["affectations"].source_id) == {"P001"}


def test_2_conservation():
    """Pour chaque commande : kg affectés + kg non servis = kg commandés."""
    _, res = run(productrices=[("P001", "H01", 1.0, 30, 2)], commandes=BASE_CMD)   # offre 30 < demande 70
    aff = res["affectations"].groupby("commande_id").quantite_kg.sum()
    ns = res["non_servis"].groupby("commande_id").kg_non_servis.sum()
    for cid, _, _, kg, *_ in BASE_CMD:
        assert abs(aff.get(cid, 0) + ns.get(cid, 0) - kg) < 1e-4
    assert abs(ns.sum() - 40) < 1e-4
    # les commandes à la date limite la plus lointaine ou, à défaut, l'ordre d'id, sont les non servies
    assert set(res["non_servis"].raison) == {"offre_insuffisante"}


def test_3_offre():
    """Pour chaque productrice : kg affectés + kg_restant = kg_declares."""
    _, res = run(productrices=BASE_PROD, commandes=BASE_CMD)
    pris = res["affectations"].groupby("source_id").quantite_kg.sum()
    for r in res["offre_restante"].itertuples():
        assert abs(pris.get(r.productrice_id, 0) + r.kg_restant - 100) < 1e-4


def test_4_commande_groupee_s_max():
    """Aucune productrice ne dépasse s_max * D dans une commande groupée."""
    prods = [("P001", "H01", 1.0, 100, 2), ("P002", "H01", 2.0, 100, 2), ("P003", "H01", 3.0, 100, 2)]
    _, res = run(productrices=prods, commandes=[("GRP001", "groupee", "Z01", 100, 1, 2, 1)])
    assert res["affectations"].quantite_kg.max() <= 0.4 * 100 + 1e-6
    assert abs(res["affectations"].quantite_kg.sum() - 100) < 1e-4


def test_5_effet_de_lambda():
    """lambda = 0 ou 100 : alpha = 0 ; lambda = 1000 : alpha = 0,35 ; coût et alpha croissent avec lambda."""
    resultats = []
    for lam in (0.0, 100.0, 1000.0):
        _, res = run(productrices=BASE_PROD, commandes=BASE_CMD, override={"lambda_equite_dt": lam})
        resultats.append((kpi(res, "alpha", "PR01"), kpi(res, "cout_estime_total")))
    assert resultats[0][0] < 1e-6 and resultats[1][0] < 1e-6
    assert abs(resultats[2][0] - 0.35) < 1e-6
    assert resultats[2][1] > resultats[0][1]                      # l'équité coûte plus cher
    assert abs(resultats[2][1] - 375.0) < 1e-4                    # 305 + 35 kg * 2 DT d'écart


def test_6_peremption():
    """À coût égal, le stock de classe >= duree_vie - 1 est vendu avant le stock plus jeune."""
    _, res = run(productrices=[("P001", "H01", 1.0, 100, 2)],
                 commandes=[("CMD00001", "individuelle", "Z01", 40, 1, 2, 1)],
                 stock=[("H01", 1, 50), ("H01", 2, 50)], params={"bonus_peremption_dt_kg": 1.0})
    stock = res["affectations"][res["affectations"].source_type == "stock"]
    assert set(stock.classe_age) == {2} and abs(stock.quantite_kg.sum() - 40) < 1e-4
    assert abs(kpi(res, "kg_stock_peremption_vendu") - 40) < 1e-4


def test_7_hub_secondaire():
    """L'offre du hub de la zone (20 kg) est < rho * D : le hub voisin est ajouté, navette comprise."""
    prods = [("P001", "H01", 1.0, 20, 2), ("P002", "H02", 1.0, 100, 2)]
    d, res = run(productrices=prods, hubs=["H01", "H02"], navettes=[("H02", "H01", 1.5, 1)],
                 zones={"Z01": "H01", "Z02": "H01"}, commandes=[("CMD00001", "individuelle", "Z01", 60, 1, 2, 1)])
    assert res["hubs_retenus"]["IND-Z01-PR01"] == ["H01", "H02"]
    aff = res["affectations"].groupby("source_id").quantite_kg.sum()
    assert abs(aff["P001"] - 20) < 1e-4 and abs(aff["P002"] - 40) < 1e-4
    # coût : 20*(1+.5+2) + 40*(1+.5+2+1.5+.5) = 70 + 220 = 290
    assert abs(kpi(res, "cout_estime_total") - 290.0) < 1e-4


def test_8_aucune_source_eligible():
    """Grade insuffisant : la commande est écrite dans non_servis_M2 avec la bonne raison."""
    _, res = run(productrices=[("P001", "H01", 1.0, 100, 1)],
                 commandes=[("GRP001", "groupee", "Z01", 50, 1, 2, 3)])
    assert list(res["non_servis"].raison) == ["aucune_source_eligible"]
    assert res["affectations"].empty


def test_9_fichiers_cumulatifs():
    """Relancer la même semaine remplace ses lignes sans doubler le fichier."""
    d, _ = run(productrices=BASE_PROD, commandes=BASE_CMD)
    run_M2(1, d)
    aff = pd.read_csv(d / "affectations_M2.csv")
    assert abs(aff.quantite_kg.sum() - 70) < 1e-4
    assert list(pd.read_csv(d / "kpi_M2.csv").semaine.unique()) == [1]


if __name__ == "__main__":
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    for t in tests:
        t()
        print("OK ", t.__name__)
    print(f"{len(tests)} tests réussis")