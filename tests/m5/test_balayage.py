"""Balayage de référence (note M5 §6, test 4) avec fenêtres serrées."""
import dataclasses

from fabrique import fabriquer
from m5.balayage import balayage
from m5.io_m5 import Instance, Visite, charger_donnees, evaluer_route


def _don(tmp_path):
    return charger_donnees(fabriquer(str(tmp_path)), 1)


def test_fenetres_serrees_tout_servi(tmp_path):
    """Départ 420 + service hub 15 = 435. Le plus proche voisin prend d'abord C0003 (5 min, avant P001
    à égalité), d'où P002 (fenêtre [440, 450]) n'est plus atteignable à temps. L'ordre
    P002 -> C0003 -> P001 est admissible : le balayage doit tout servir."""
    don = _don(tmp_path)
    v1 = [v for v in don.vehicules if v.vehicule_id == "V01"][0]
    vis = [Visite("P001", [], 50.0, 420, 1080, 10), Visite("P002", [], 50.0, 440, 450, 10),
           Visite("C0003", [], 50.0, 420, 1080, 10)]
    inst = Instance("H01", 1, "collecte", vis, [v1], don.points["H01"].s)
    r = balayage(inst, don.matrices, don.params, don.points)
    assert r["omis"] == []
    seq = r["routes"]["V01"]
    assert sorted(seq) == ["C0003", "P001", "P002"] and seq[0] == "P002"
    ev = evaluer_route(inst, v1, seq, don.matrices, don.params, v1.heure_debut_min)
    assert ev["problemes"] == []
    assert r["cout"] == ev["cout"]  # même fonction que l'objectif de l'étape 2, aucune pénalité


def test_visite_proposee_a_un_autre_vehicule(tmp_path):
    """P001 et C0001 ont la même fenêtre [440, 440] et sont à 5 min du hub : un véhicule ne peut pas
    servir les deux. La visite qui ne rentre pas dans le premier est proposée au second."""
    don = _don(tmp_path)
    vehs = [v for v in don.vehicules if v.vehicule_id in ("V01", "V03")]
    vis = [Visite("P001", [], 50.0, 440, 440, 10), Visite("C0001", [], 50.0, 440, 440, 10)]
    inst = Instance("H01", 1, "collecte", vis, vehs, don.points["H01"].s)
    r = balayage(inst, don.matrices, don.params, don.points)
    assert r["omis"] == []
    assert sorted(len(s) for s in r["routes"].values()) == [1, 1]
    vpar = {v.vehicule_id: v for v in vehs}
    attendu = sum(evaluer_route(inst, vpar[vid], s, don.matrices, don.params)["cout"] for vid, s in r["routes"].items())
    assert abs(r["cout"] - attendu) < 1e-9


def test_omise_si_aucune_place(tmp_path):
    """Une visite impossible (fenêtre avant l'arrivée au plus tôt) est omise avec la pénalité."""
    don = _don(tmp_path)
    v1 = [v for v in don.vehicules if v.vehicule_id == "V01"][0]
    vis = [Visite("P001", [], 50.0, 420, 430, 10), Visite("P002", [], 50.0, 420, 1080, 10)]
    inst = Instance("H01", 1, "collecte", vis, [v1], don.points["H01"].s)
    r = balayage(inst, don.matrices, don.params, don.points)
    assert r["omis"] == ["P001"]
    ev = evaluer_route(inst, v1, r["routes"]["V01"], don.matrices, don.params)
    assert abs(r["cout"] - (ev["cout"] + don.params["penalite_non_servi_M5_dt"])) < 1e-9
