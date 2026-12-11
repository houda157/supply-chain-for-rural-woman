"""Fabrique à la main des fichiers d'entrée de M6, au format exact du Catalogue des fichiers.

Cycle testé : t = 1 (coûts réels), t + 1 = 2 (prix à fixer).
Zones : Z01, Z02 (hub H01), Z03 (hub H02, sans commande en semaine 1).
"""
from __future__ import annotations

from pathlib import Path

import pandas as pd


def _csv(d: Path, nom: str, colonnes: list[str], lignes: list[list]) -> None:
    pd.DataFrame(lignes, columns=colonnes).to_csv(d / nom, index=False, encoding="utf-8")


def fabrique(d: Path, *, frais_max=8, ecart=3, commission_max=0.20, frais_fixes=10,
             budget=30, remise_max=0.10, stock_peremption_pr02=0,
             cout_collecte_facteur=1.0, seulement_reference=False) -> Path:
    d = Path(d)
    d.mkdir(parents=True, exist_ok=True)

    _csv(d, "parametres.csv", ["cle", "valeur", "unite", "utilise_par"], [
        ["kg_moyen_commande", 5, "kg", "R2, M6"],
        ["frais_max_dt", frais_max, "DT", "M6"],
        ["ecart_frais_max_dt", ecart, "DT", "M6"],
        ["taux_commission_max", commission_max, "0-1", "M6"],
        ["frais_fixes_plateforme_dt_semaine", frais_fixes, "DT", "M6"],
    ])
    _csv(d, "affectation_zones.csv", ["zone_id", "hub_id"],
         [["Z01", "H01"], ["Z02", "H01"], ["Z03", "H02"]])
    _csv(d, "produits.csv", ["produit_id", "prix_catalogue_dt_kg", "valeur_perte_dt_kg"],
         [["PR01", 10, 2], ["PR02", 10, 8], ["PR03", 20, 5]])

    niveaux = [
        ["frais", "NF1", 0, 0], ["frais", "NF2", 3, 0], ["frais", "NF3", 5, 1], ["frais", "NF4", 8, 0],
        ["commission", "NC1", 0.02, 0], ["commission", "NC2", 0.04, 0], ["commission", "NC3", 0.08, 1],
        ["commission", "NC4", 0.20, 0],
        ["remise", "NR1", 0, 1], ["remise", "NR2", 0.05, 0], ["remise", "NR3", 0.10, 0], ["remise", "NR4", 0.20, 0],
    ]
    if seulement_reference:
        niveaux = [n for n in niveaux if n[3] == 1]
    _csv(d, "niveaux_prix.csv", ["type_prix", "niveau_id", "valeur", "reference"], niveaux)

    coef_frais = {"NF1": 1.3, "NF2": 1.15, "NF3": 1.0, "NF4": 0.8}
    _csv(d, "reponse_frais.csv", ["zone_id", "niveau_frais_id", "coef_demande"],
         [[z, n, k] for z in ("Z01", "Z02", "Z03") for n, k in coef_frais.items()])
    # PR02 : réaction faible (une remise ne rapporte que grâce au stock proche de la péremption)
    coef_remise = {
        "PR01": {"NR1": 1.0, "NR2": 1.03, "NR3": 1.06, "NR4": 1.12},
        "PR02": {"NR1": 1.0, "NR2": 1.04, "NR3": 1.08, "NR4": 1.15},
        "PR03": {"NR1": 1.0, "NR2": 1.03, "NR3": 1.06, "NR4": 1.12},
    }
    _csv(d, "reponse_remise.csv", ["produit_id", "niveau_remise_id", "coef_demande"],
         [[p, n, k] for p, dic in coef_remise.items() for n, k in dic.items()])

    _csv(d, "calendrier.csv", ["semaine", "budget_promo_dt", "remise_max"],
         [[1, 0, 0], [2, budget, remise_max]])
    _csv(d, "demande_base.csv", ["zone_id", "produit_id", "semaine", "kg"], [
        ["Z01", "PR01", 2, 20], ["Z01", "PR02", 2, 10], ["Z01", "PR03", 2, 10],
        ["Z02", "PR01", 2, 15], ["Z02", "PR02", 2, 5], ["Z02", "PR03", 2, 5],
        ["Z03", "PR01", 2, 10], ["Z03", "PR02", 2, 10], ["Z03", "PR03", 2, 5],
    ])
    _csv(d, "offres.csv", ["productrice_id", "produit_id", "semaine", "kg_declares"],
         [["P001", "PR01", 2, 100], ["P001", "PR02", 2, 40], ["P002", "PR03", 2, 100]])
    _csv(d, "stock_hubs.csv", ["semaine", "hub_id", "produit_id", "classe_age", "kg"],
         [[2, "H01", "PR01", 1, 30], [2, "H01", "PR02", 2, 40]])
    _csv(d, "stock_peremption.csv", ["semaine", "hub_id", "produit_id", "kg"],
         [[2, "H01", "PR02", stock_peremption_pr02]])
    _csv(d, "commandes_groupees.csv", ["commande_id", "client_id", "produit_id", "quantite_kg",
                                       "semaine", "delai_max_jours", "grade_min"],
         [["GRP002", "C0900", "PR03", 60, 2, 3, 2]])

    # --- Semaine 1 : commandes, tournées, canaux ---
    _csv(d, "commandes.csv", ["commande_id", "type_commande", "client_id", "zone_id", "produit_id",
                              "quantite_kg", "semaine", "jour_commande", "delai_max_jours", "grade_min"], [
        ["CMD00001", "individuelle", "C0001", "Z01", "PR01", 10, 1, 1, 3, 1],
        ["CMD00004", "individuelle", "C0001", "Z01", "PR01", 5, 1, 1, 3, 1],
        ["CMD00002", "individuelle", "C0002", "Z01", "PR02", 5, 1, 1, 3, 1],
        ["CMD00003", "individuelle", "C0003", "Z02", "PR01", 8, 1, 1, 3, 1],
        ["CMD00005", "individuelle", "C0004", "Z02", "PR02", 4, 1, 1, 3, 1],
        ["GRP001", "groupee", "C0900", "Z01", "PR03", 50, 1, 1, 3, 2],
    ])
    _csv(d, "troncons_M4.csv", ["semaine", "ligne_id", "type_arret", "commande_id", "source_type",
                                "source_id", "classe_age", "produit_id", "quantite_kg"], [
        [1, "L0001", "livraison", "CMD00001", "productrice", "P001", "", "PR01", 10],
        [1, "L0001", "livraison", "CMD00004", "productrice", "P001", "", "PR01", 5],
        [1, "L0002", "livraison", "CMD00002", "productrice", "P001", "", "PR02", 5],
        [1, "L0003", "livraison", "CMD00003", "productrice", "P001", "", "PR01", 8],
        [1, "L0004", "navette", "CMD00003", "productrice", "P001", "", "PR01", 8],
        [1, "L0005", "collecte", "DEPOT-P001-PR01", "productrice", "P001", "", "PR01", 20],
        [1, "L0006", "collecte", "DEPOT-P002-PR03", "productrice", "P002", "", "PR03", 20],
    ])
    f = cout_collecte_facteur
    _csv(d, "cout_reel_points.csv", ["semaine", "jour", "point_id", "hub_id", "type_arret", "zone_id",
                                     "ligne_ids", "commande_ids", "quantite_kg", "cout_detour_dt"], [
        [1, 1, "C0001", "H01", "livraison", "Z01", "L0001", "CMD00001;CMD00004", 15, 9.0],
        [1, 2, "C0002", "H01", "livraison", "Z01", "L0002", "CMD00002", 5, 4.0],
        [1, 3, "C0003", "H01", "livraison", "Z02", "L0003", "CMD00003", 8, 6.0],
        [1, 3, "H01", "H01", "navette", "Z02", "L0004", "CMD00003", 8, 2.0],
        [1, 1, "P001", "H01", "collecte", "Z01", "L0005", "DEPOT-P001-PR01", 20, 12.0 * f],
        [1, 2, "P002", "H01", "collecte", "Z02", "L0006", "DEPOT-P002-PR03", 20, 8.0 * f],
    ])
    _csv(d, "canaux_externes.csv", ["semaine", "commande_id", "canal_id", "hub_id", "quantite_kg", "cout_dt"],
         [[1, "CMD00005", "POSTE", "H01", 4, 5.0]])
    return d