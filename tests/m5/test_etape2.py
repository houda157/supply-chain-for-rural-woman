"""Étape 2 (VRPTW, note M5 3.3 à 3.5) : test 2 (force brute) et test 5 (charge × pente) de la note M5 §6."""
import itertools
import math

import pytest

from fabrique import fabriquer
from m5.etape1_jours import nouvel_env
from m5.etape2_vrptw import resoudre_vrptw
from m5.filtre_graphe import liens_possibles
from m5.io_m5 import Instance, Matrices, Vehicule, Visite, charger_donnees


@pytest.fixture
def env():
    e = nouvel_env()
    yield e
    e.dispose()


# ---------------------------------------------------------------------------
# Test 2 : force brute sur 4 visites
# ---------------------------------------------------------------------------
FEN = {"P001": (420, 1080), "P002": (480, 1080), "P004": (420, 1080), "C0003": (420, 470)}
KG = {"P001": 120.0, "P002": 80.0, "P004": 150.0, "C0003": 60.0}


def _cout_brut(perm, don, v, pts, s0):
    """Coût d'une route écrit ici sans Gurobi ni code de M5 : None si non admissible."""
    p = don.params
    actif = int(p["activer_charge_pente"]) == 1
    rows = don.matrices.d
    noeuds = ["H01"] + list(perm) + ["H01"]
    T, charge, cout = v.heure_debut_min, 0.0, v.cout_fixe_dt
    for k in range(1, len(noeuds)):
        i, j = noeuds[k - 1], noeuds[k]
        km, mn, mo, acc = rows[(i, j, "camionnette")]
        if not acc:
            return None
        s = s0 if k == 1 else pts[i].s
        T = T + s + math.ceil(mn - 1e-9)
        cout += v.cout_km_dt * km
        if actif:
            cout += p["prix_gasoil_dt_l"] * p["beta_l_kg_m"] * mo * (v.poids_vide_kg + charge)
        if j != "H01" or k < len(noeuds) - 1:
            a, b = FEN[j]
            T = max(T, a)
            if T > b:
                return None
            charge += KG[j]
    if T > v.heure_fin_min or charge > v.capacite_kg:
        return None
    return cout


@pytest.mark.parametrize("pente", [0, 1])
def test_force_brute_4_visites(tmp_path, env, pente):
    don = charger_donnees(fabriquer(str(tmp_path), params={"activer_charge_pente": pente}), 1)
    v1 = [v for v in don.vehicules if v.vehicule_id == "V01"][0]
    pts, s0 = don.points, don.points["H01"].s
    vis = [Visite(p, [], KG[p], FEN[p][0], FEN[p][1], pts[p].s) for p in sorted(FEN)]
    inst = Instance("H01", 1, "collecte", vis, [v1], s0)
    pi = don.params["penalite_non_servi_M5_dt"]
    # toutes les permutations de tous les sous-ensembles (les visites absentes sont omises, pénalité)
    meilleur = pi * len(vis)
    for k in range(1, len(vis) + 1):
        for perm in itertools.permutations(sorted(FEN), k):
            c = _cout_brut(perm, don, v1, pts, s0)
            if c is not None:
                meilleur = min(meilleur, c + pi * (len(vis) - k))
    assert meilleur < pi  # toutes les visites sont servables
    liens = {"camionnette": liens_possibles(inst, "camionnette", don.matrices)}
    r = resoudre_vrptw(inst, liens, don.matrices, don.params, env, None,
                       {"etape": 2, "hub_id": "H01", "jour": 1, "instance": "collecte", "variante": "normal"})
    assert r["info"]["statut"] == "OPTIMAL"
    assert r["info"]["objectif"] == pytest.approx(meilleur, abs=1e-6)
    assert _cout_brut(r["routes"]["V01"], don, v1, pts, s0) == pytest.approx(meilleur, abs=1e-6)


# ---------------------------------------------------------------------------
# Test 5 : charge × pente sur une petite boucle de livraison avec une forte montée
# ---------------------------------------------------------------------------
# Altitudes : hub H et client B en bas (0 m), client A en haut (300 m). B reçoit 400 kg, A 50 kg.
# Ordre H -> A -> B -> H : 30 km, on monte 300 m avec 450 kg.
# Ordre H -> B -> A -> H : 31 km, on monte 300 m avec 50 kg seulement.
MAT = {("H", "A"): (10.0, 10.0, 300.0), ("A", "B"): (10.0, 10.0, 0.0), ("B", "H"): (10.0, 10.0, 0.0),
       ("H", "B"): (10.5, 10.5, 0.0), ("B", "A"): (10.0, 10.0, 300.0), ("A", "H"): (10.5, 10.5, 0.0)}
P_GASOIL, BETA, W, KAPPA, F = 2.0, 0.0001, 1500.0, 0.5, 50.0


def _params(pente):
    return {"activer_charge_pente": pente, "prix_gasoil_dt_l": P_GASOIL, "beta_l_kg_m": BETA,
            "penalite_non_servi_M5_dt": 1000.0, "time_limit_s": 30, "mip_gap": 0.0}


def _main(ordre, pente):
    """Coût calculé à la main : F + κ·km + p·β·m_ij·(W + charge sur le lien)."""
    q = {"A": 50.0, "B": 400.0}
    noeuds = ["H"] + ordre + ["H"]
    charge = sum(q.values())
    cout = F
    for i, j in zip(noeuds, noeuds[1:]):
        km, _, m = MAT[(i, j)]
        cout += KAPPA * km + (P_GASOIL * BETA * m * (W + charge) if pente else 0.0)
        charge -= q.get(j, 0.0)
    return cout


@pytest.mark.parametrize("pente,ordre", [(0, ["A", "B"]), (1, ["B", "A"])])
def test_charge_pente_change_ordre(env, pente, ordre):
    mat = Matrices({(i, j, "camionnette"): (km, mn, mo, True) for (i, j), (km, mn, mo) in MAT.items()})
    v = Vehicule("V01", "H", "camionnette", 500.0, W, F, KAPPA, 0, 10000, 1)
    vis = [Visite("A", [], 50.0, 0, 10000, 0), Visite("B", [], 400.0, 0, 10000, 0)]
    inst = Instance("H", 1, "livraison", vis, [v], 0)
    liens = {"camionnette": liens_possibles(inst, "camionnette", mat)}
    r = resoudre_vrptw(inst, liens, mat, _params(pente), env, None,
                       {"etape": 2, "hub_id": "H", "jour": 1, "instance": "livraison", "variante": "normal"})
    assert r["routes"] == {"V01": ordre}
    assert r["info"]["objectif"] == pytest.approx(_main(ordre, pente), abs=1e-6)
    autre = list(reversed(ordre))
    assert _main(ordre, pente) < _main(autre, pente)
    if pente:
        # 65.5 DT de km et de fixe + 0.0002 · 300 · (1500 + 50) = 93 DT de carburant
        assert r["info"]["objectif"] == pytest.approx(65.5 + 93.0)
