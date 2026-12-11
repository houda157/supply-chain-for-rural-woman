"""Pré-contrôle de fraîcheur et visites mixtes (décision de l'utilisatrice du 2026-12-10, H11).

Limite de fraîcheur des données fabriquées : heure_cueillette_min + 60 · 4 h (PR01 frais, PR02 sec).
"""
import csv
import os

from fabrique import fabriquer
from m5.run_M5 import run_M5
from m5.simulateur import simuler


def _lire(d, nom):
    with open(os.path.join(d, nom), encoding="utf-8") as f:
        return list(csv.DictReader(f))


def _run(tmp_path, lignes, params=None):
    d = fabriquer(str(tmp_path), params=params, lignes=lignes)
    stats = []
    run_M5(1, d, stats=stats)
    assert simuler(d, 1) == []
    ns = {r["ligne_id"]: r["raison"] for r in _lire(d, "non_servis_M5.csv")}
    visites = [r for r in _lire(d, "tournees.csv") if r["ligne_ids"]]
    return ns, visites, stats


def test_a_fraiche_impossible_seche_servie(tmp_path):
    """P002 ouvre à 650 > limite 600 : la ligne fraîche est non servie (fraicheur) ; la ligne sèche du même
    point, même jour, est servie avec sa fenêtre normale (arrivée >= 650, donc après la limite de fraîcheur)."""
    lignes = [("L0001", "P002", "collecte", "H01", "PR01", "CMD00001", 20, 1, 1, 1),
              ("L0002", "P002", "collecte", "H01", "PR02", "CMD00002", 80, 1, 1, 0)]
    ns, visites, stats = _run(tmp_path, lignes)
    assert ns == {"L0001": "fraicheur"}
    assert len(visites) == 1 and visites[0]["ligne_ids"] == "L0002"
    assert 650 <= int(visites[0]["heure_arrivee_min"]) and int(visites[0]["heure_arrivee_min"]) > 600
    # la ligne fraîche ne prend ni jour ni capacité : elle n'est pas dans le modèle de l'étape 1, qui ne
    # contient que L0002 : delta (1 jour) + n + y (3 véhicules, jour 1, collecte) = 5 variables
    assert stats[0]["etape"] == 1 and stats[0]["NumVars"] == 5


def test_b_fraiche_faisable_regroupee(tmp_path):
    """Plante fraîche faisable et ligne sèche au même point le même jour : une seule visite, dont l'heure
    d'arrivée respecte la limite de fraîcheur (fenêtre la plus courte pour toute la visite)."""
    lignes = [("L0001", "P004", "collecte", "H01", "PR01", "CMD00001", 20, 1, 1, 1),
              ("L0002", "P004", "collecte", "H01", "PR02", "CMD00002", 80, 1, 1, 0),
              ("L0003", "P002", "collecte", "H01", "PR02", "CMD00003", 50, 1, 1, 0)]
    ns, visites, _ = _run(tmp_path, lignes)
    assert ns == {}
    p4 = [r for r in visites if r["point_id"] == "P004"]
    assert len(p4) == 1 and p4[0]["ligne_ids"] == "L0001;L0002"
    assert int(p4[0]["heure_arrivee_min"]) <= 360 + 60 * 4


def test_c_fenetre_existe_sans_aller_retour(tmp_path):
    """heure_cueillette_min = 200 : limite 440. P005 (vallée) : fenêtre limitée [420, 440] non vide, mais
    l'arrivée au plus tôt est 420 + 15 (service du hub) + 16 (trajet arrondi) = 451 > 440 : fraicheur.
    La ligne sèche du même point est servie avec sa fenêtre normale."""
    lignes = [("L0001", "P005", "collecte", "H01", "PR01", "CMD00001", 20, 1, 1, 1),
              ("L0002", "P005", "collecte", "H01", "PR02", "CMD00002", 80, 1, 1, 0)]
    ns, visites, _ = _run(tmp_path, lignes, params={"heure_cueillette_min": 200})
    assert ns == {"L0001": "fraicheur"}
    assert len(visites) == 1 and visites[0]["ligne_ids"] == "L0002"
    assert int(visites[0]["heure_arrivee_min"]) > 440


def test_priorite_jour_et_acces_avant_fraicheur(tmp_path):
    """Une ligne fraîche impossible qui relève déjà de jour_indisponible ou d'acces garde cette raison."""
    lignes = [("L0001", "P003", "collecte", "H01", "PR01", "CMD00001", 20, 3, 3, 1),  # P003 : jours 1;2;4
              ("L0002", "P008", "collecte", "H01", "PR01", "CMD00002", 20, 1, 1, 1),  # P008 : aucun accès
              ("L0003", "P002", "collecte", "H01", "PR01", "CMD00003", 20, 3, 3, 1)]  # fraicheur
    ns, _, _ = _run(tmp_path, lignes, params={"heure_cueillette_min": 100})
    assert ns == {"L0001": "jour_indisponible", "L0002": "acces", "L0003": "fraicheur"}


# ---------------------------------------------------------------------------
# (e) La fenêtre courte d'une visite mixte faisable impose l'ordre des visites
# ---------------------------------------------------------------------------
# P = P001 (une ligne fraîche faisable + une ligne sèche), Q = P002 (ligne sèche), hub H01.
# Matrices asymétriques écrites à la main (minutes = km) :
#   H -> Q -> P -> H : 10 + 10 + 10 = 30 km (le moins cher) ; arrivée en P = 420 + 15 + 10 + 10 + 10 = 465
#   H -> P -> Q -> H : 20 + 20 + 20 = 60 km ;                  arrivée en P = 420 + 15 + 20 = 455
# heure_cueillette_min = 220 -> limite de fraîcheur 220 + 60 · 4 = 460, fenêtre normale de P : [420, 1080].
# Un seul véhicule V01 (fixe 50 DT, 0,5 DT/km) : coût 50 + 0,5 · 30 = 65 ou 50 + 0,5 · 60 = 80.
KM_E = {("H01", "P002"): 10, ("P002", "P001"): 10, ("P001", "H01"): 10,
        ("H01", "P001"): 20, ("P001", "P002"): 20, ("P002", "H01"): 20}
LIMITE_E = 220 + 60 * 4


def _donnees_e(dossier, avec_fraiche):
    lignes = [("L0002", "P001", "collecte", "H01", "PR02", "CMD00002", 80, 1, 1, 0),
              ("L0003", "P002", "collecte", "H01", "PR02", "CMD00003", 50, 1, 1, 0)]
    if avec_fraiche:
        lignes.insert(0, ("L0001", "P001", "collecte", "H01", "PR01", "CMD00001", 20, 1, 1, 1))
    d = fabriquer(dossier, params={"heure_cueillette_min": 220}, lignes=lignes,
                  fenetres={"P001": (420, 1080), "P002": (420, 1080)})
    with open(os.path.join(d, "matrices.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["from_id", "to_id", "type_vehicule", "km", "minutes", "montee_m", "descente_m", "accessible"])
        for typ in ("camionnette", "4x4"):
            for (i, j), km in KM_E.items():
                w.writerow([i, j, typ, km, km, 0, 0, 1])
    with open(os.path.join(d, "flotte.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["vehicule_id", "hub_id", "type_vehicule", "capacite_kg", "poids_vide_kg", "cout_fixe_dt",
                    "cout_km_dt", "heure_debut_min", "heure_fin_min", "disponible"])
        w.writerow(["V01", "H01", "camionnette", 500, 1500, 50, 0.5, 420, 1080, 1])
    return d


def _cout_main(ordre):
    noeuds = ["H01"] + ordre + ["H01"]
    return 50 + 0.5 * sum(KM_E[(i, j)] for i, j in zip(noeuds, noeuds[1:]))


def _resultat_e(d):
    stats = []
    run_M5(1, d, stats=stats)
    assert simuler(d, 1) == []
    visites = sorted((r for r in _lire(d, "tournees.csv") if r["ligne_ids"]), key=lambda r: int(r["rang"]))
    obj = [s["objectif"] for s in stats if s["etape"] == 2]
    assert len(obj) == 1 and all(s["statut"] == "OPTIMAL" for s in stats)
    return visites, obj[0], _lire(d, "non_servis_M5.csv")


def test_e_fenetre_courte_impose_l_ordre(tmp_path):
    assert _cout_main(["P002", "P001"]) == 65 and _cout_main(["P001", "P002"]) == 80
    # visite mixte faisable : la fenêtre courte [420, 460] s'applique à toute la visite en P
    visites, obj, ns = _resultat_e(_donnees_e(str(tmp_path / "mixte"), avec_fraiche=True))
    assert ns == []
    assert [r["point_id"] for r in visites] == ["P001", "P002"]  # P avant Q
    p = visites[0]
    assert p["ligne_ids"] == "L0001;L0002"  # une seule visite avec les deux lignes
    assert int(p["heure_arrivee_min"]) <= LIMITE_E
    assert obj == _cout_main(["P001", "P002"]) == 80  # l'ordre le plus cher, imposé par la fenêtre courte
    # témoin : sans la ligne fraîche, la fenêtre normale laisse passer l'ordre le moins cher
    visites, obj, ns = _resultat_e(_donnees_e(str(tmp_path / "temoin"), avec_fraiche=False))
    assert ns == []
    assert [r["point_id"] for r in visites] == ["P002", "P001"]
    assert int(visites[1]["heure_arrivee_min"]) > LIMITE_E
    assert obj == _cout_main(["P002", "P001"]) == 65
