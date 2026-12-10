"""Lecture et écriture des colonnes (Catalogue des fichiers), fichiers cumulatifs (Conventions §5)."""
import csv
import os

import pandas as pd
import pytest

from fabrique import fabriquer
from m5.io_m5 import COLONNES_CATALOGUE, charger_donnees, ecrire_cumulatif, fmt


def test_lecture_entrees(tmp_path):
    d = fabriquer(str(tmp_path))
    don = charger_donnees(d, 1)
    assert len(don.lignes) == 14
    l2 = [l for l in don.lignes if l.ligne_id == "L0002"][0]
    assert l2.commande_ids == ["CMD00002", "CMD00003"]
    assert l2.instance == "collecte"
    assert [l.instance for l in don.lignes if l.type_arret == "navette"] == ["livraison"]
    # seuls les véhicules disponible = 1
    assert sorted(v.vehicule_id for v in don.vehicules) == ["V01", "V02", "V03"]
    # la location utilise les lignes camionnette
    v3 = [v for v in don.vehicules if v.vehicule_id == "V03"][0]
    assert v3.type_matrice == "camionnette"
    assert don.points["P003"].jours == {1, 2, 4}
    assert don.produits["PR02"] is None and don.produits["PR01"] == 4
    # autres semaines ignorées
    assert charger_donnees(d, 2).lignes == []


def test_colonne_manquante(tmp_path):
    d = fabriquer(str(tmp_path))
    df = pd.read_csv(os.path.join(d, "points_M4.csv"), dtype=str)
    df.drop(columns=["plante_fraiche"]).to_csv(os.path.join(d, "points_M4.csv"), index=False)
    with pytest.raises(ValueError, match="plante_fraiche"):
        charger_donnees(d, 1)


def test_parametre_manquant(tmp_path):
    d = fabriquer(str(tmp_path))
    df = pd.read_csv(os.path.join(d, "parametres.csv"), dtype=str)
    df[df["cle"] != "k_min_liens"].to_csv(os.path.join(d, "parametres.csv"), index=False)
    with pytest.raises(ValueError, match="k_min_liens"):
        charger_donnees(d, 1)


def test_fmt():
    assert fmt(12.5) == "12.5"
    assert fmt(12.0) == "12"
    assert fmt(3) == "3"
    assert fmt(1.005, 2) in ("1", "1.01", "1.0")
    assert fmt(-0.0) == "0"
    assert fmt(None) == ""


def _lire(chemin):
    with open(chemin, encoding="utf-8") as f:
        return list(csv.reader(f))


def test_cumulatif_autres_semaines_intactes(tmp_path):
    chemin = str(tmp_path / "tournees.csv")
    cols = COLONNES_CATALOGUE["tournees.csv"]
    # fichier absent : créé avec ses en-têtes, même sans ligne
    ecrire_cumulatif(chemin, "tournees.csv", 3, [])
    assert _lire(chemin) == [cols]
    def r(sem, rang, pt):
        return {"semaine": sem, "jour": 1, "hub_id": "H01", "vehicule_id": "V01", "instance": "collecte",
                "rang": rang, "point_id": pt, "ligne_ids": "", "heure_arrivee_min": 420, "charge_apres_kg": "0"}
    ecrire_cumulatif(chemin, "tournees.csv", 1, [r(1, 0, "H01"), r(1, 1, "P001")])
    ecrire_cumulatif(chemin, "tournees.csv", 2, [r(2, 0, "H01")])
    avant = [l for l in _lire(chemin) if l[0] == "1"]
    ecrire_cumulatif(chemin, "tournees.csv", 2, [r(2, 0, "H01"), r(2, 1, "P009")])
    apres = _lire(chemin)
    assert apres[0] == cols
    assert [l for l in apres if l[0] == "1"] == avant
    assert [l[6] for l in apres if l[0] == "2"] == ["H01", "P009"]
    # réécriture de la semaine 2 sans ligne : la semaine 1 reste
    ecrire_cumulatif(chemin, "tournees.csv", 2, [])
    assert [l for l in _lire(chemin)[1:]] == avant
