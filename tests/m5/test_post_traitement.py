"""Coût de détour (M5 3.7, 2.) et priorité des raisons de non-service (M5 3.7, 3.)."""
import pytest

from fabrique import fabriquer
from m5.io_m5 import Instance, Ligne, Visite, charger_donnees, jours_possibles
from m5.post_traitement import couts_detour, raison_non_service


def _route(don, instance="collecte"):
    vis = [Visite("P001", [], 100.0, 420, 1080, 10), Visite("P002", [], 300.0, 420, 1080, 10)]
    v1 = [v for v in don.vehicules if v.vehicule_id == "V01"][0]
    inst = Instance("H01", 1, instance, vis, [v1], don.points["H01"].s)
    return inst, v1


def test_detour_sans_pente(tmp_path):
    don = charger_donnees(fabriquer(str(tmp_path)), 1)
    inst, v1 = _route(don)
    # km : H01->P001 5, P001->P002 5, P002->H01 10, H01->P002 10 ; κ = 0.5 ; F = 50 ; kg 100 / 300
    d = couts_detour(inst, v1, ["P001", "P002"], don.matrices, don.params)
    assert d[0] == pytest.approx(0.5 * (5 + 5 - 10) + 50 * 100 / 400)
    assert d[1] == pytest.approx(0.5 * (5 + 10 - 5) + 50 * 300 / 400)


def test_detour_avec_pente(tmp_path):
    don = charger_donnees(fabriquer(str(tmp_path), params={"activer_charge_pente": 1}), 1)
    inst, v1 = _route(don)
    pb, W = 2.0 * 0.0001, 1500
    # montées : H01->P001 20, P001->P002 30, P002->H01 0, H01->P002 50, P001->H01 0
    c_h_p1 = 0.5 * 5 + pb * 20 * (W + 0)
    c_p1_p2 = 0.5 * 5 + pb * 30 * (W + 100)
    c_p2_h = 0.5 * 10 + pb * 0 * (W + 400)
    c_h_p2 = 0.5 * 10 + pb * 50 * (W + 0)        # sans P001, la charge sur H01->P002 reste 0
    c_p1_h = 0.5 * 5 + pb * 0 * (W + 100)
    d = couts_detour(inst, v1, ["P001", "P002"], don.matrices, don.params)
    assert d[0] == pytest.approx(c_h_p1 + c_p1_p2 - c_h_p2 + 12.5)
    assert d[1] == pytest.approx(c_p1_p2 + c_p2_h - c_p1_h + 37.5)


def _ligne(lid, point, typ="collecte", prod="PR02", jmin=1, jmax=2, frais=0):
    return Ligne(lid, point, typ, "H01", prod, ["CMD00099"], 10.0, jmin, jmax, frais)


def test_priorite_raisons(tmp_path):
    don = charger_donnees(fabriquer(str(tmp_path)), 1)
    vh = [v for v in don.vehicules if v.hub_id == "H01"]

    def raison(l):
        return raison_non_service(l, jours_possibles(l, don.points), vh, don)

    # jour_indisponible avant acces : P008 inaccessible, et sans jour possible (P008 : jours {1}, fenêtre [3, 3])
    l = _ligne("X1", "P008", jmin=3, jmax=3)
    don.points["P008"].jours = {1}
    assert raison(l) == "jour_indisponible"
    # acces avant fraicheur : P008 inaccessible, plante fraîche avec fenêtre vide
    don.points["P008"].a = 700
    assert raison(_ligne("X2", "P008", prod="PR01", frais=1, jmin=1, jmax=1)) == "acces"
    # fraicheur : P002 ouvre à 650, limite 360 + 60 * 4 = 600
    assert raison(_ligne("X3", "P002", prod="PR01", frais=1)) == "fraicheur"
    # la même plante en livraison n'est pas concernée par la fraîcheur
    assert raison(_ligne("X4", "P002", typ="livraison", prod="PR01", frais=1)) == "capacite"
    # fenetre : C0001 fenêtre [420, 430] ; départ 420 + service hub 15 + trajet 5 = 440 > 430
    don.points["C0001"].a, don.points["C0001"].b = 420, 430
    assert raison(_ligne("X5", "C0001", typ="livraison")) == "fenetre"
    # fenetre : fenêtre vide
    don.points["C0002"].a, don.points["C0002"].b = 900, 800
    assert raison(_ligne("X6", "C0002", typ="livraison")) == "fenetre"
    # sinon capacite
    assert raison(_ligne("X7", "P001")) == "capacite"
    # acces : hub sans véhicule
    assert raison_non_service(_ligne("X8", "P001"), [1], [], don) == "acces"
    # fraîcheur de la visite (ligne sèche regroupée avec une ligne fraîche au même point)
    sec, frais = _ligne("X9", "P002"), _ligne("X10", "P002", prod="PR01", frais=1)
    assert raison_non_service(sec, [1], vh, don, [sec, frais]) == "fraicheur"
