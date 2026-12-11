"""Heuristique de balayage (sweep) de référence, sans Gurobi (note M5 §6, test 4).

Mêmes visites, mêmes véhicules que l'instance de l'étape 2 :
1. tri des visites par angle autour du hub (lat/lon de points.csv) ;
2. remplissage des véhicules (par capacité décroissante) dans l'ordre des angles ;
3. dans chaque groupe, ordre du plus proche voisin (minutes) : à chaque pas, la plus proche parmi
   les visites encore admissibles (arrivée <= b_j et retour au hub possible avant l_v) ;
4. une visite du groupe qui n'a pas trouvé de place est insérée à la place admissible la moins
   chère de la tournée ; sinon elle est proposée aux véhicules suivants, puis à toutes les tournées
   déjà construites ; elle n'est omise (pénalité) que si elle ne rentre nulle part.
Le coût est calculé avec exactement la fonction objectif de l'étape 2 (io_m5.evaluer_route).
"""
from __future__ import annotations

import math

from .io_m5 import DEPART, RETOUR, Instance, evaluer_route


def arcs_route(seq: list) -> set:
    """Liens (i, j) d'une route, avec DEPART / RETOUR pour le hub."""
    noeuds = [DEPART] + list(seq) + [RETOUR]
    return {(noeuds[k], noeuds[k + 1]) for k in range(len(noeuds) - 1)}


def _meilleure_insertion(inst, v, seq, vi, mat, params):
    """Place admissible la moins chère pour la visite vi dans la route seq du véhicule v (None si aucune)."""
    if sum(inst.visite(p).q for p in seq) + vi.q > v.capacite_kg + 1e-9:
        return None
    base = evaluer_route(inst, v, seq, mat, params, v.heure_debut_min)["cout"] if seq else 0.0
    meilleur = None
    for k in range(len(seq) + 1):
        essai = seq[:k] + [vi.point_id] + seq[k:]
        ev = evaluer_route(inst, v, essai, mat, params, v.heure_debut_min)
        if ev["problemes"]:
            continue
        delta = ev["cout"] - base
        if meilleur is None or delta < meilleur[0] - 1e-12:
            meilleur = (delta, essai)
    return None if meilleur is None else meilleur[1]


def balayage(inst: Instance, mat, params: dict, points: dict) -> dict:
    """Renvoie {"routes": {vid: [pid...]}, "t0": {vid: e_v}, "omis": [pid...], "cout": float, "arcs": {vid: set}}."""
    hub = inst.hub_id
    hp = points.get(hub)

    def angle(vi):
        p = points.get(vi.point_id)
        if hp is None or p is None:
            return 0.0
        return math.atan2(p.lat - hp.lat, p.lon - hp.lon)

    restantes = sorted(inst.visites, key=lambda vi: (angle(vi), vi.point_id))
    omis = [vi for vi in restantes if vi.a > vi.b]
    restantes = [vi for vi in restantes if vi.a <= vi.b]
    vehicules = [v for v in sorted(inst.vehicules, key=lambda v: (-v.capacite_kg, v.vehicule_id))
                 if v.heure_debut_min <= v.heure_fin_min]
    routes = {}
    for v in vehicules:
        if not restantes:
            break
        typ = v.type_matrice
        # 2. remplissage par capacité (visites accessibles au véhicule seulement), dans l'ordre des angles
        groupe, charge = [], 0.0
        for vi in restantes:
            if not (mat.accessible(hub, vi.point_id, typ) and mat.accessible(vi.point_id, hub, typ)):
                continue
            if charge + vi.q <= v.capacite_kg + 1e-9:
                groupe.append(vi)
                charge += vi.q
        ids = {vi.point_id for vi in groupe}
        restantes = [vi for vi in restantes if vi.point_id not in ids]
        # 3. plus proche voisin parmi les visites encore admissibles
        seq, cur, T, s_cur = [], hub, v.heure_debut_min, inst.s0
        cand = list(groupe)
        while cand:
            options = []
            for vi in cand:
                p = vi.point_id
                if not mat.accessible(cur, p, typ):
                    continue
                arr = max(vi.a, T + s_cur + mat.t(cur, p, typ))
                if arr > vi.b or arr + vi.s + mat.t(p, hub, typ) > v.heure_fin_min:
                    continue
                options.append((mat.minutes(cur, p, typ), p, arr, vi))
            if not options:
                break
            _, p, arr, vi = min(options, key=lambda o: (o[0], o[1]))
            seq.append(p)
            cand.remove(vi)
            cur, T, s_cur = p, arr, vi.s
        # 4. visites sans place : meilleure insertion admissible (les plus urgentes d'abord),
        #    sinon proposées aux véhicules suivants
        for vi in sorted(cand, key=lambda x: (x.b, x.point_id)):
            essai = _meilleure_insertion(inst, v, seq, vi, mat, params)
            if essai is not None:
                seq = essai
            else:
                restantes.append(vi)
        restantes.sort(key=lambda vi: (angle(vi), vi.point_id))
        if seq:
            routes[v.vehicule_id] = seq
    # dernière chance : insertion dans n'importe quelle tournée (ou véhicule encore libre)
    for vi in sorted(restantes, key=lambda x: (x.b, x.point_id)):
        meilleur = None
        for v in vehicules:
            typ = v.type_matrice
            if not (mat.accessible(hub, vi.point_id, typ) and mat.accessible(vi.point_id, hub, typ)):
                continue
            seq = routes.get(v.vehicule_id, [])
            essai = _meilleure_insertion(inst, v, seq, vi, mat, params)
            if essai is None:
                continue
            delta = evaluer_route(inst, v, essai, mat, params, v.heure_debut_min)["cout"] - \
                (evaluer_route(inst, v, seq, mat, params, v.heure_debut_min)["cout"] if seq else 0.0)
            if meilleur is None or delta < meilleur[0] - 1e-12:
                meilleur = (delta, v.vehicule_id, essai)
        if meilleur is None:
            omis.append(vi)  # ne rentre nulle part : omise (pénalité)
        else:
            routes[meilleur[1]] = meilleur[2]
    vpar = {v.vehicule_id: v for v in inst.vehicules}
    t0 = {vid: vpar[vid].heure_debut_min for vid in routes}
    cout = params["penalite_non_servi_M5_dt"] * len(omis)
    for vid, seq in routes.items():
        ev = evaluer_route(inst, vpar[vid], seq, mat, params, t0[vid])
        if ev["problemes"]:
            print(f"[M5] avertissement : route du balayage {vid} non admissible au rejeu : {ev['problemes']}")
        cout += ev["cout"]
    return {"routes": routes, "t0": t0, "omis": sorted(vi.point_id for vi in omis), "cout": cout,
            "arcs": {vid: arcs_route(seq) for vid, seq in routes.items()}}
