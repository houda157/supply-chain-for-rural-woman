"""Étape 1 (PLNE d'affectation aux jours, note M5 3.1) : tests unitaires sur les données fabriquées."""
import pytest

from fabrique import fabriquer
from m5.etape1_jours import nouvel_env, resoudre_etape1
from m5.io_m5 import Ligne, charger_donnees, jours_possibles


@pytest.fixture
def don(tmp_path):
    return charger_donnees(fabriquer(str(tmp_path)), 1)


@pytest.fixture
def env():
    e = nouvel_env()
    yield e
    e.dispose()


def _l(lid, point, kg, jmin, jmax, typ="collecte"):
    return Ligne(lid, point, typ, "H01", "PR02", ["CMD00001"], float(kg), jmin, jmax, 0)


def _veh(don, *ids):
    return [v for v in don.vehicules if v.vehicule_id in ids]


def _resout(don, env, lignes, vehs, stats=None):
    r = resoudre_etape1("H01", lignes, vehs, don, 0.5, env, stats)
    assert r["info"]["statut"] == "OPTIMAL"
    return r


def test_D_et_une_affectation_ou_non_servie(don, env):
    # P003 : jours_disponibles 1;2;4 ; fenêtre [1, 3] -> D = {1, 2} ; fenêtre [3, 3] -> D vide
    a, b = _l("A", "P003", 50, 1, 3), _l("B", "P003", 50, 3, 3)
    assert jours_possibles(a, don.points) == [1, 2]
    assert jours_possibles(b, don.points) == []
    stats = []
    r = _resout(don, env, [a, b], _veh(don, "V01"), stats)
    assert r["jours"]["A"] in (1, 2)
    assert "B" not in r["jours"]  # n_B = 1 (aucun jour possible)
    # objectif = coût fixe de V01 + pénalité de B - κ̄ · économie (aucune paire avec B : pas de jour commun)
    assert stats[0]["objectif"] == pytest.approx(50 + 1000)


def test_capacite_par_jour_et_instance(don, env):
    # trois lignes de 200 kg possibles seulement le jour 1, une camionnette de 500 kg : deux servies
    ls = [_l(f"L{k}", p, 200, 1, 1) for k, p in enumerate(["P001", "P002", "P004"])]
    r = _resout(don, env, ls, _veh(don, "V01"))
    assert len(r["jours"]) == 2 and set(r["jours"].values()) == {1}
    assert r["y"] == {("V01", 1, "collecte")}
    # avec un second jour possible, les trois sont servies (deux tournées, deux jours)
    ls = [_l(f"L{k}", p, 200, 1, 2) for k, p in enumerate(["P001", "P002", "P004"])]
    r = _resout(don, env, ls, _veh(don, "V01"))
    assert len(r["jours"]) == 3
    for d in (1, 2):
        assert sum(200 for j in r["jours"].values() if j == d) <= 500


def test_capacite_4x4(don, env):
    # P007 n'est accessible qu'en 4x4 : sans 4x4, la ligne ne peut pas être servie
    l = _l("A", "P007", 100, 1, 1)
    r = _resout(don, env, [l], _veh(don, "V01"))
    assert r["jours"] == {} and r["y"] == set()
    # avec le 4x4 (300 kg) : servie, et c'est le 4x4 qui est affecté
    r = _resout(don, env, [l], _veh(don, "V01", "V02"))
    assert r["jours"] == {"A": 1} and ("V02", 1, "collecte") in r["y"]
    # 400 kg « 4x4 seulement » > 300 kg de capacité 4x4 : une seule des deux lignes de 200 kg
    ls = [_l("A", "P007", 200, 1, 1), _l("B", "P007", 200, 1, 1)]
    r = _resout(don, env, ls, _veh(don, "V01", "V02"))
    assert len(r["jours"]) == 1


def test_une_instance_par_vehicule_et_par_jour(don, env):
    # une collecte et une livraison, toutes deux seulement le jour 1, un seul véhicule
    ls = [_l("A", "P001", 50, 1, 1), _l("B", "C0001", 50, 1, 1, typ="livraison")]
    r = _resout(don, env, ls, _veh(don, "V01"))
    assert len(r["jours"]) == 1 and len(r["y"]) == 1
    # avec deux véhicules, les deux instances ont lieu le même jour, chacune avec son véhicule
    r = _resout(don, env, ls, _veh(don, "V01", "V03"))
    assert len(r["jours"]) == 2
    assert {m for (_, _, m) in r["y"]} == {"collecte", "livraison"}
    assert len({vid for (vid, _, _) in r["y"]}) == 2


def test_navette_dans_instance_livraison(don, env):
    ls = [_l("A", "H02", 50, 2, 2, typ="navette")]
    r = _resout(don, env, ls, _veh(don, "V01"))
    assert r["y"] == {("V01", 2, "livraison")}


def test_gamma_regroupe_meme_point(don, env):
    # deux lignes du même point, jours possibles {1, 2} et {2, 3} : l'économie pousse au jour commun 2
    ls = [_l("A", "P005", 50, 1, 2), _l("B", "P005", 50, 2, 3)]
    r = _resout(don, env, ls, _veh(don, "V01"))
    assert r["jours"] == {"A": 2, "B": 2}
