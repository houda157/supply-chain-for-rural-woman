"""Filtre du graphe (M5 3.2) : liens gardés et retirés, vallée par arête-pont, économies de l'étape 1."""
import os

from fabrique import fabriquer
from m5.filtre_graphe import (GrapheRoutier, economie_etape1, groupes_vallees, liens_gardes,
                              liens_possibles, paires_gardees)
from m5.io_m5 import DEPART, RETOUR, Instance, Visite, charger_donnees


def _don(tmp_path, **params):
    d = fabriquer(str(tmp_path), params=params or None)
    return d, charger_donnees(d, 1)


def _inst(don, pids, vehs=("V01",), q=None, fen=None):
    q = q or {}
    fen = fen or {}
    vis = []
    for p in pids:
        pt = don.points[p]
        a, b = fen.get(p, (pt.a, pt.b))
        vis.append(Visite(point_id=p, lignes=[], q=q.get(p, 10.0), a=a, b=b, s=pt.s))
    return Instance(hub_id="H01", jour=1, instance="collecte", visites=vis,
                    vehicules=[v for v in don.vehicules if v.vehicule_id in vehs], s0=don.points["H01"].s)


def test_vallee_par_arete_pont(tmp_path):
    d, don = _don(tmp_path)
    g = GrapheRoutier(os.path.join(d, "reseau.graphml"), don.points)
    assert frozenset(("P001", "J")) in g.ponts
    assert frozenset(("C0001", "P007")) in g.ponts
    assert frozenset(("H01", "P001")) not in g.ponts
    groupes = groupes_vallees(g, "H01", ["P001", "P002", "P005", "P006", "C0003"])
    assert groupes == [{"P005", "P006"}]


def test_liens_gardes_seulement_hub_et_vallee(tmp_path):
    # k = 0 voisin et seuil d'économie inatteignable : restent les liens hub et les liens de vallée
    d, don = _don(tmp_path, k_min_liens=0, seuil_economie_km=1000)
    pids = ["P001", "P002", "P004", "P005", "P006"]
    inst = _inst(don, pids)
    g = GrapheRoutier(os.path.join(d, "reseau.graphml"), don.points)
    vall = groupes_vallees(g, "H01", pids)
    garde, possibles = liens_gardes(inst, "camionnette", don.matrices, don.params, vall)
    attendu = {(DEPART, p) for p in pids} | {(p, RETOUR) for p in pids} | {("P005", "P006"), ("P006", "P005")}
    assert garde == attendu
    # sans filtre : tous les liens possibles
    garde_sf, _ = liens_gardes(inst, "camionnette", don.matrices, don.params, vall, sans_filtre=True)
    assert garde_sf == possibles
    assert len(possibles) == 5 * 4 + 2 * 5


def test_k_plus_proches_voisins_deux_sens(tmp_path):
    d, don = _don(tmp_path, k_min_liens=1, seuil_economie_km=1000)
    pids = ["P001", "P002", "C0003"]
    inst = _inst(don, pids)
    garde, _ = liens_gardes(inst, "camionnette", don.matrices, don.params, [])
    # plus proche de P001 : P002 (5 min) ; de P002 : P001 (5 min) ; de C0003 : P001 (10 min, contre 15 pour P002)
    assert ("P001", "P002") in garde and ("P002", "P001") in garde
    assert ("C0003", "P001") in garde and ("P001", "C0003") in garde
    assert ("C0003", "P002") not in garde and ("P002", "C0003") not in garde


def test_lien_economie(tmp_path):
    d, don = _don(tmp_path, k_min_liens=0, seuil_economie_km=9.9)
    inst = _inst(don, ["P001", "P002", "C0002"])
    garde, _ = liens_gardes(inst, "camionnette", don.matrices, don.params, [])
    # économie P001-P002 = 5 + 10 - 5 = 10 >= 9.9 ; P001-C0002 = 5 + 10 - 15 = 0
    assert ("P001", "P002") in garde and ("P002", "P001") in garde
    assert ("P001", "C0002") not in garde


def test_retrait_acces_temps_charge(tmp_path):
    d, don = _don(tmp_path)
    # accès : P007 n'est accessible qu'en 4x4
    inst = _inst(don, ["P001", "P007"], vehs=("V01", "V02"))
    p_cam = liens_possibles(inst, "camionnette", don.matrices)
    p_4x4 = liens_possibles(inst, "4x4", don.matrices)
    assert all("P007" not in l for l in p_cam)
    assert (DEPART, "P007") in p_4x4 and ("P007", RETOUR) in p_4x4
    # temps : a_P001 + s + t(P001 -> P002) = 420 + 10 + 5 > b_P002 = 430
    inst = _inst(don, ["P001", "P002"], fen={"P002": (420, 430)})
    p = liens_possibles(inst, "camionnette", don.matrices)
    assert ("P001", "P002") not in p
    assert ("P002", "P001") in p
    # charge : 300 + 250 > max Q = 500 (V01 seul)
    inst = _inst(don, ["P001", "P002"], q={"P001": 300, "P002": 250})
    p = liens_possibles(inst, "camionnette", don.matrices)
    assert ("P001", "P002") not in p and ("P002", "P001") not in p
    assert (DEPART, "P001") in p


def test_paires_etape1(tmp_path):
    d, don = _don(tmp_path)
    ls = [l for l in don.lignes if l.ligne_id in ("L0001", "L0002", "L0003", "L0005", "L0014")]
    # même point : P005 (L0003, L0005), P002 (L0002, L0014) toujours gardées
    paires = paires_gardees(ls, don.matrices, "H01", 0)
    assert set(paires) == {("L0003", "L0005"), ("L0002", "L0014")}
    assert abs(paires[("L0003", "L0005")] - 2 * don.matrices.km("H01", "P005", "camionnette")) < 1e-9
    # km 4x4 quand la camionnette n'a pas d'accès (P007)
    s = economie_etape1(don.matrices, "H01", "P007", "C0001")
    assert abs(s - (10 + 5 - 5)) < 1e-6
