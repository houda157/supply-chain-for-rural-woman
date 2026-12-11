"""run_M5 de bout en bout sur des données fabriquées, contrôlé par le simulateur (note M5 §6)."""
import csv
import os

import gurobipy as gp
import pytest

import m5.etape1_jours as e1
from fabrique import LIGNES, fabriquer
from m5.io_m5 import COLONNES_CATALOGUE, charger_donnees
from m5.run_M5 import run_M5
from m5.simulateur import simuler

SORTIES = ["tournees.csv", "non_servis_M5.csv", "cout_reel_points.csv", "kpi_M5.csv"]


def _lire(d, nom):
    with open(os.path.join(d, nom), encoding="utf-8") as f:
        return list(csv.DictReader(f))


def _entetes(d, nom):
    with open(os.path.join(d, nom), encoding="utf-8") as f:
        return next(csv.reader(f))


def _verifie_commun(d, stats):
    for nom in SORTIES:
        assert _entetes(d, nom) == COLONNES_CATALOGUE[nom]
    assert simuler(d, 1) == []
    for s in stats:
        assert s["statut"] == "OPTIMAL", s
        assert set(e1.CLES_STATS) <= set(s)
        if s["etape"] == 2:
            assert s["objectif"] == pytest.approx(s["cout_solution_recalcule"], abs=1e-6)
            if s["variante"] == "normal":
                assert s["objectif"] <= s["cout_balayage"] + 1e-6
            else:
                # test 4 : la solution du balayage fixée est admissible et donne le même coût
                assert s["objectif"] == pytest.approx(s["cout_balayage"], abs=1e-6)


def test_run_M5_simulateur(tmp_path):
    d = fabriquer(str(tmp_path))
    stats = []
    run_M5(1, d, verifier_balayage_fixe=True, stats=stats)
    _verifie_commun(d, stats)
    assert any(s["variante"] == "balayage_fixe" for s in stats)
    ns = {r["ligne_id"]: r["raison"] for r in _lire(d, "non_servis_M5.csv")}
    assert ns == {"L0012": "jour_indisponible", "L0013": "acces", "L0014": "fraicheur"}
    # P007 (piste) servi par le 4x4
    t = _lire(d, "tournees.csv")
    assert {r["vehicule_id"] for r in t if r["point_id"] == "P007"} == {"V02"}
    # les deux lignes de P005 forment une seule visite
    cr = _lire(d, "cout_reel_points.csv")
    p5 = [r for r in cr if r["point_id"] == "P005"]
    assert len(p5) == 1 and p5[0]["ligne_ids"] == "L0003;L0005" and float(p5[0]["quantite_kg"]) == 110
    # test 6 : chaque ligne servie l'est un jour compris entre son jour_min et son jour_max
    bornes = {l[0]: (l[7], l[8]) for l in LIGNES}
    for r in t:
        for lid in filter(None, r["ligne_ids"].split(";")):
            assert bornes[lid][0] <= int(r["jour"]) <= bornes[lid][1], (lid, r["jour"])
    kp = {(r["indicateur"], r["element_id"]): r["valeur"] for r in _lire(d, "kpi_M5.csv")}
    assert kp[("nb_arrets_non_servis", "")] == "3"
    assert ("ecart_vs_balayage", "") in kp
    # cout_total_dt = somme sur les tournées de (coût fixe + κ_v · km) (H15, charge × pente inactive) ;
    # km_total = somme des km ; recalculés ici depuis tournees.csv, matrices.csv et flotte.csv
    don = charger_donnees(d, 1)
    vpar = {v.vehicule_id: v for v in don.vehicules}
    cout, km = 0.0, 0.0
    tours = {}
    for r in t:
        tours.setdefault((r["jour"], r["vehicule_id"]), []).append(r)
    for (_, vid), rs in tours.items():
        rs.sort(key=lambda r: int(r["rang"]))
        v = vpar[vid]
        cout += v.cout_fixe_dt
        for a, b in zip(rs, rs[1:]):
            k = don.matrices.km(a["point_id"], b["point_id"], v.type_matrice)
            km += k
            cout += v.cout_km_dt * k
    assert float(kp[("cout_total_dt", "H01")]) == pytest.approx(cout, abs=0.006)
    assert float(kp[("km_total", "H01")]) == pytest.approx(km, abs=1e-4)
    assert kp[("nb_vehicules_jour", "H01")] == str(len(tours))


def test_run_M5_charge_pente(tmp_path):
    d = fabriquer(str(tmp_path), params={"activer_charge_pente": 1})
    stats = []
    run_M5(1, d, verifier_balayage_fixe=True, stats=stats)
    _verifie_commun(d, stats)
    kp = {(r["indicateur"], r["element_id"]): r["valeur"] for r in _lire(d, "kpi_M5.csv")}
    assert float(kp[("carburant_l", "")]) > 0


def test_sans_filtre_pas_plus_cher(tmp_path):
    d = fabriquer(str(tmp_path), params={"k_min_liens": 0, "seuil_economie_km": 1000})
    s1, s2 = [], []
    run_M5(1, d, stats=s1, replanifications_max=0)  # mêmes jours des deux côtés
    run_M5(1, d, stats=s2, sans_filtre=True, replanifications_max=0)
    assert simuler(d, 1) == []
    o1 = {(s["jour"], s["instance"]): s for s in s1 if s["etape"] == 2}
    o2 = {(s["jour"], s["instance"]): s for s in s2 if s["etape"] == 2}
    assert o1.keys() == o2.keys()
    for k in o1:
        assert o2[k]["objectif"] <= o1[k]["objectif"] + 1e-6
        assert o2[k]["nb_liens_gardes"] == o2[k]["nb_liens_possibles"]
        assert o1[k]["nb_liens_gardes"] <= o1[k]["nb_liens_possibles"]


def test_semaine_vide_et_cumul(tmp_path):
    d = fabriquer(str(tmp_path))
    run_M5(1, d)
    avant = {nom: [r for r in _lire(d, nom) if r["semaine"] == "1"] for nom in SORTIES}
    run_M5(4, d)  # aucune ligne en semaine 4
    for nom in SORTIES:
        assert _entetes(d, nom) == COLONNES_CATALOGUE[nom]
        lignes = _lire(d, nom)
        assert [r for r in lignes if r["semaine"] == "1" and nom != "kpi_M5.csv"] == \
               [r for r in avant[nom] if nom != "kpi_M5.csv"]
    k4 = [r for r in _lire(d, "kpi_M5.csv") if r["semaine"] == "4"]
    assert k4 and all(float(r["valeur"]) == 0 for r in k4 if r["indicateur"] != "temps_calcul_s")
    assert not [r for r in _lire(d, "tournees.csv") if r["semaine"] == "4"]
    # relancer la semaine 1 ne duplique pas ses lignes
    run_M5(1, d)
    for nom in ["tournees.csv", "non_servis_M5.csv", "cout_reel_points.csv"]:
        assert [r for r in _lire(d, nom) if r["semaine"] == "1"] == avant[nom]
    assert len([r for r in _lire(d, "kpi_M5.csv") if r["semaine"] == "1"]) == len(avant["kpi_M5.csv"])


def test_licence_trop_grande(tmp_path, monkeypatch):
    """Erreur 10010 (licence restreinte) à l'étape 1 : statut TROP_GRAND_LICENCE, pas de plantage,
    lignes du hub non servies avec leur raison."""
    vrai = e1.optimiser

    def gonfle(model, params, contexte, stats):
        if contexte["etape"] == 1:
            model.addVars(2100)
        return vrai(model, params, contexte, stats)

    monkeypatch.setattr(e1, "optimiser", gonfle)
    d = fabriquer(str(tmp_path))
    stats = []
    run_M5(1, d, stats=stats)
    if stats[0]["statut"] != "TROP_GRAND_LICENCE":
        pytest.skip("licence Gurobi non restreinte : l'erreur 10010 ne se produit pas")
    assert stats[0]["erreur"] and "10010" in stats[0]["erreur"]
    assert len(stats) == 1
    ns = _lire(d, "non_servis_M5.csv")
    assert len(ns) == 14
    assert simuler(d, 1) == []


def test_ligne_commande(tmp_path):
    import subprocess
    import sys
    d = fabriquer(str(tmp_path))
    env = dict(os.environ, PYTHONPATH=os.path.join(os.path.dirname(__file__), "..", "..", "src"))
    r = subprocess.run([sys.executable, "-m", "m5.run_M5", "1", d], env=env, capture_output=True)
    assert r.returncode == 0, r.stderr
    assert simuler(d, 1) == []


def test_journee_trop_chargee_replanifiee(tmp_path):
    """Trois collectes légères mais aux fenêtres courtes et lointaines : une par jour et par camionnette.
    L'étape 1 les groupe (les kg tiennent) ; le retour de l'étape 2 doit les répartir."""
    ls = [("L0001", "P001", "collecte", "H01", "PR02", "CMD00001", 10, 1, 6, 0),
          ("L0002", "C0003", "collecte", "H01", "PR02", "CMD00002", 10, 1, 6, 0),
          ("L0003", "P002", "collecte", "H01", "PR02", "CMD00003", 10, 1, 6, 0)]
    fen = {"P001": (600, 605), "C0003": (600, 605), "P002": (600, 605)}
    d = fabriquer(str(tmp_path), lignes=ls, fenetres=fen)
    run_M5(1, d, sans_filtre=True, replanifications_max=0)
    assert len(_lire(d, "non_servis_M5.csv")) > 0
    run_M5(1, d, sans_filtre=True)
    assert _lire(d, "non_servis_M5.csv") == []
    assert simuler(d, 1) == []
