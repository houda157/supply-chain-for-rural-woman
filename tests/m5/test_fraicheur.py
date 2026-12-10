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
