"""Étape 2 : VRPTW sur graphe filtré, une instance par (hub, jour, type) (note M5 3.2 à 3.5).

PLNE (x binaires, T entiers) ; PLM si activer_charge_pente = 1 (charges w continues).
"""
from __future__ import annotations

import gurobipy as gp
from gurobipy import GRB

from .etape1_jours import optimiser
from .filtre_graphe import visites_valides
from .io_m5 import DEPART, RETOUR, Instance, Visite, evaluer_route, fenetre


def construire_instance(hub_id: str, jour: int, m: str, lignes: list, vehicules: list, donnees) -> Instance:
    """Nœuds de l'instance (M5 3.2, 1.) : les lignes d'un même point affectées au même jour et à la même
    instance forment une visite de quantité q_i = somme des q_l ; fenêtre (M5 3.2, 2.)."""
    par_point = {}
    for l in sorted(lignes, key=lambda x: x.ligne_id):
        par_point.setdefault(l.point_id, []).append(l)
    visites = []
    for pid in sorted(par_point):
        ls = par_point[pid]
        pt = donnees.points[pid]
        a, b = fenetre(pt, ls, donnees.produits, donnees.params)
        visites.append(Visite(point_id=pid, lignes=ls, q=sum(l.quantite_kg for l in ls), a=a, b=b, s=pt.s))
    hub_pt = donnees.points.get(hub_id)
    return Instance(hub_id=hub_id, jour=jour, instance=m, visites=visites,
                    vehicules=sorted(vehicules, key=lambda v: v.vehicule_id),
                    s0=hub_pt.s if hub_pt is not None else 0)


def resoudre_vrptw(inst: Instance, liens: dict, mat, params: dict, env, stats, contexte: dict,
                   fixer: dict | None = None) -> dict:
    """Construit et résout le VRPTW d'une instance.

    liens : {type de matrice: set((i, j))} (DEPART / RETOUR pour le hub).
    fixer : {vehicule_id: set((i, j))} -> x fixés (1 sur ces liens, 0 ailleurs) (test 4 de la note).
    Renvoie {"info", "routes": {vid: [pid...]}, "t0": {vid: int}, "omis": [pid...]}."""
    actif = int(params["activer_charge_pente"]) == 1
    pi = params["penalite_non_servi_M5_dt"]
    p_gasoil, beta = params["prix_gasoil_dt_l"], params["beta_l_kg_m"]
    hub = inst.hub_id
    vis = {v.point_id: v for v in visites_valides(inst)}

    def pid(n):
        return hub if n in (DEPART, RETOUR) else n

    model = gp.Model(f"M5_etape2_{hub}_{inst.jour}_{inst.instance}", env=env)
    x, sortants, entrants = {}, {}, {}
    vehs = [v for v in inst.vehicules if v.heure_debut_min <= v.heure_fin_min]
    for v in vehs:
        for (i, j) in sorted(liens.get(v.type_matrice, set())):
            var = model.addVar(vtype=GRB.BINARY, name=f"x[{i},{j},{v.vehicule_id}]")
            x[i, j, v.vehicule_id] = var
            sortants.setdefault((i, v.vehicule_id), []).append((j, var))
            entrants.setdefault((j, v.vehicule_id), []).append((i, var))
    u = {v.vehicule_id: model.addVar(vtype=GRB.BINARY, name=f"u[{v.vehicule_id}]") for v in vehs}
    o = {vi.point_id: model.addVar(vtype=GRB.BINARY, name=f"o[{vi.point_id}]") for vi in inst.visites}
    # M5 3.5 fenêtres : a_i <= T_iv <= b_i, T_0v >= e_v, T_0'v <= l_v (bornes des variables entières)
    T = {}
    for v in vehs:
        vid = v.vehicule_id
        T[DEPART, vid] = model.addVar(vtype=GRB.INTEGER, lb=v.heure_debut_min, ub=v.heure_fin_min, name=f"T[0,{vid}]")
        T[RETOUR, vid] = model.addVar(vtype=GRB.INTEGER, lb=v.heure_debut_min, ub=v.heure_fin_min, name=f"T[0p,{vid}]")
        for p, vi in vis.items():
            if (p, vid) in sortants or (p, vid) in entrants:
                T[p, vid] = model.addVar(vtype=GRB.INTEGER, lb=vi.a, ub=vi.b, name=f"T[{p},{vid}]")
    w = {}
    if actif:
        for (i, j, vid) in x:
            w[i, j, vid] = model.addVar(lb=0.0, name=f"w[{i},{j},{vid}]")

    vpar = {v.vehicule_id: v for v in vehs}
    # M5 3.4 objectif
    obj = gp.quicksum(v.cout_fixe_dt * u[v.vehicule_id] for v in vehs)
    obj += gp.quicksum(vpar[vid].cout_km_dt * mat.km(pid(i), pid(j), vpar[vid].type_matrice) * var
                       for (i, j, vid), var in x.items())
    obj += pi * gp.quicksum(o.values())
    if actif:
        obj += gp.quicksum(p_gasoil * beta * mat.montee(pid(i), pid(j), vpar[vid].type_matrice)
                           * (vpar[vid].poids_vide_kg * var + w[i, j, vid])
                           for (i, j, vid), var in x.items())
    model.setObjective(obj, GRB.MINIMIZE)

    # M5 3.5 chaque visite servie une fois ou non servie
    for vi in inst.visites:
        p = vi.point_id
        model.addConstr(gp.quicksum(var for v in vehs for (_, var) in sortants.get((p, v.vehicule_id), []))
                        + o[p] == 1, name=f"servie[{p}]")
    for v in vehs:
        vid = v.vehicule_id
        # M5 3.5 départ : sum_j x_0jv = u_v
        model.addConstr(gp.quicksum(var for (_, var) in sortants.get((DEPART, vid), [])) == u[vid], name=f"depart[{vid}]")
        # M5 3.5 conservation : sum_j x_jiv = sum_j x_ijv
        for p in vis:
            ent = entrants.get((p, vid), [])
            sor = sortants.get((p, vid), [])
            if ent or sor:
                model.addConstr(gp.quicksum(var for _, var in ent) == gp.quicksum(var for _, var in sor),
                                name=f"conservation[{p},{vid}]")
        # M5 3.5 retour : sum_i x_i0'v = u_v
        model.addConstr(gp.quicksum(var for (_, var) in entrants.get((RETOUR, vid), [])) == u[vid], name=f"retour[{vid}]")
        # M5 3.5 capacité : sum_i q_i sum_j x_ijv <= Q_v u_v
        model.addConstr(gp.quicksum(vis[p].q * var for p in vis for (_, var) in sortants.get((p, vid), []))
                        <= v.capacite_kg * u[vid], name=f"capacite[{vid}]")

    # M5 3.5 temps : T_jv >= T_iv + s_i + t_ij - M_ij (1 - x_ijv), M_ij = max(0, b_i + s_i + t_ij - a_j)
    zero = []
    for (i, j, vid), var in x.items():
        v = vpar[vid]
        t_ij = mat.t(pid(i), pid(j), v.type_matrice)
        s_i = inst.s0 if i == DEPART else vis[i].s
        b_i = v.heure_fin_min if i == DEPART else vis[i].b
        a_j = v.heure_debut_min if j == RETOUR else vis[j].a
        M = max(0, b_i + s_i + t_ij - a_j)
        model.addConstr(T[j, vid] >= T[i, vid] + s_i + t_ij - M * (1 - var), name=f"temps[{i},{j},{vid}]")
        if i != DEPART and j != RETOUR and s_i + t_ij == 0:
            zero.append((i, j))
    # Sécurité anti-sous-tour : lien gardé avec s_i + t_ij = 0 -> contraintes MTZ dans cette instance
    if zero:
        n = len(vis)
        r = {p: model.addVar(lb=1, ub=n, name=f"r_mtz[{p}]") for p in vis}
        for (i, j) in sorted(set(zero)):
            sx = gp.quicksum(x[i, j, vid] for vid in vpar if (i, j, vid) in x)
            model.addConstr(r[j] >= r[i] + 1 - n * (1 - sx), name=f"mtz[{i},{j}]")  # MTZ (sécurité, consigne M5)

    if actif:
        for v in vehs:
            vid = v.vehicule_id
            for p, vi in vis.items():
                ent = [w[i, p, vid] for (i, _) in entrants.get((p, vid), [])]
                sor = [w[p, j, vid] for (j, _) in sortants.get((p, vid), [])]
                if not ent and not sor:
                    continue
                servi = gp.quicksum(var for (_, var) in sortants.get((p, vid), []))
                if inst.instance == "collecte":
                    # M5 3.5 charge collecte : sum_j w_ijv - sum_j w_jiv = q_i sum_j x_ijv
                    model.addConstr(gp.quicksum(sor) - gp.quicksum(ent) == vi.q * servi, name=f"charge[{p},{vid}]")
                else:
                    # M5 3.5 charge livraison : sum_j w_jiv - sum_j w_ijv = q_i sum_j x_ijv
                    model.addConstr(gp.quicksum(ent) - gp.quicksum(sor) == vi.q * servi, name=f"charge[{p},{vid}]")
        for (i, j, vid), var in x.items():
            if inst.instance == "collecte" and i == DEPART:
                model.addConstr(w[i, j, vid] == 0, name=f"w_depart_nul[{j},{vid}]")  # M5 3.5 w_0jv = 0
            if inst.instance == "livraison" and j == RETOUR:
                model.addConstr(w[i, j, vid] == 0, name=f"w_retour_nul[{i},{vid}]")  # M5 3.5 w_i0'v = 0
            # M5 3.5 w_ijv <= Q_v x_ijv
            model.addConstr(w[i, j, vid] <= vpar[vid].capacite_kg * var, name=f"w_cap[{i},{j},{vid}]")

    if fixer is not None:
        for (i, j, vid), var in x.items():
            val = 1.0 if (i, j) in fixer.get(vid, set()) else 0.0
            var.LB = val
            var.UB = val
        manquants = [(vid, a) for vid, arcs in fixer.items() for a in arcs if (a[0], a[1], vid) not in x]
        if manquants:
            print(f"[M5] avertissement : liens du balayage absents du modèle : {manquants}")

    info = optimiser(model, params, contexte, stats)
    routes, t0, omis = {}, {}, []
    if info["a_solution"]:
        for v in vehs:
            vid = v.vehicule_id
            if u[vid].X < 0.5:
                continue
            succ = {i: j for (i, j, vv), var in x.items() if vv == vid and var.X > 0.5}
            seq, cur = [], DEPART
            for _ in range(len(vis) + 2):
                cur = succ.get(cur)
                if cur is None or cur == RETOUR:
                    break
                seq.append(cur)
            if cur != RETOUR:
                print(f"[M5] avertissement : route de {vid} non refermée sur le hub ({seq})")
            if seq:
                routes[vid] = seq
                t0[vid] = max(v.heure_debut_min, int(round(T[DEPART, vid].X)))
        servis = {p for seq in routes.values() for p in seq}
        omis = [vi.point_id for vi in inst.visites if vi.point_id not in servis]
        # Recalcul du coût de la solution avec la même formule (contrôle de cohérence)
        cout = pi * len(omis)
        for vid, seq in routes.items():
            ev = evaluer_route(inst, vpar[vid], seq, mat, params, t0[vid])
            cout += ev["cout"]
            if ev["problemes"]:
                print(f"[M5] avertissement : route {vid} non admissible au rejeu : {ev['problemes']}")
        info["cout_solution_recalcule"] = cout
        if abs(cout - info["objectif"]) > 1e-4 * max(1.0, abs(cout)):
            print(f"[M5] avertissement : coût recalculé {cout:.4f} != objectif Gurobi {info['objectif']:.4f}")
    else:
        omis = [vi.point_id for vi in inst.visites]
    model.dispose()
    return {"info": info, "routes": routes, "t0": t0, "omis": omis}
