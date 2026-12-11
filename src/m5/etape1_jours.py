"""Étape 1 : affectation des lignes aux jours et des véhicules aux instances (PLNE, note M5 3.1).

Un modèle par hub. Contient aussi l'outil commun d'appel à Gurobi (taille affichée avant optimize,
statut TROP_GRAND_LICENCE pour l'erreur 10010 de la licence restreinte).
"""
from __future__ import annotations

import gurobipy as gp
from gurobipy import GRB

from .filtre_graphe import paires_gardees
from .io_m5 import TYPE_4X4, TYPE_CAMIONNETTE, jours_possibles

NOMS_STATUT = {getattr(GRB.Status, n): n for n in dir(GRB.Status) if n.isupper()}
CODE_TAILLE_LICENCE = 10010

CLES_STATS = ["etape", "hub_id", "jour", "instance", "variante", "NumVars", "NumConstrs", "NumIntVars",
              "statut", "objectif", "borne", "gap", "temps_s", "erreur", "nb_liens_gardes",
              "nb_liens_possibles", "cout_balayage"]


def nouvel_env() -> gp.Env:
    """Environnement Gurobi silencieux (OutputFlag = 0)."""
    env = gp.Env(empty=True)
    env.setParam("OutputFlag", 0)
    env.start()
    return env


def optimiser(model: gp.Model, params: dict, contexte: dict, stats) -> dict:
    """Règle TimeLimit / MIPGap (M5 3.6), affiche la taille, optimise, enregistre les statistiques."""
    model.Params.TimeLimit = float(params["time_limit_s"])
    model.Params.MIPGap = float(params["mip_gap"])
    model.update()
    info = {k: None for k in CLES_STATS}
    info.update(contexte)
    info.update(NumVars=model.NumVars, NumConstrs=model.NumConstrs, NumIntVars=model.NumIntVars)
    etiq = f"étape {info['etape']} hub={info['hub_id']}"
    if info.get("jour") is not None:
        etiq += f" jour={info['jour']} {info['instance']}"
    if info.get("variante") and info["variante"] != "normal":
        etiq += f" ({info['variante']})"
    print(f"[M5] {etiq} : NumVars={model.NumVars} NumConstrs={model.NumConstrs} NumIntVars={model.NumIntVars}")
    info["a_solution"] = False
    try:
        model.optimize()
        info["statut"] = NOMS_STATUT.get(model.Status, str(model.Status))
        info["temps_s"] = model.Runtime
        if model.SolCount > 0:
            info["a_solution"] = True
            info["objectif"] = model.ObjVal
            try:
                info["gap"] = model.MIPGap
            except gp.GurobiError:
                info["gap"] = 0.0
        try:
            info["borne"] = model.ObjBound
        except gp.GurobiError:
            info["borne"] = None
    except gp.GurobiError as e:
        info["statut"] = "TROP_GRAND_LICENCE" if e.errno == CODE_TAILLE_LICENCE else "ERREUR"
        info["erreur"] = f"GurobiError {e.errno} : {e}"
        print(f"[M5] {etiq} : {info['statut']} ({info['erreur']})")
    if info["statut"] not in ("OPTIMAL",):
        print(f"[M5] {etiq} : statut {info['statut']}, solution={'oui' if info['a_solution'] else 'non'}")
    if stats is not None:
        stats.append(info)
    return info


def point_4x4_seulement(mat, hub_id: str, point_id: str) -> bool:
    """« 4x4 seulement » = point inaccessible pour la camionnette dans matrices.csv (M5 3.1),
    lu sur l'aller hub -> point et le retour point -> hub (hypotheses_codeur.md, H2)."""
    return not (mat.accessible(hub_id, point_id, TYPE_CAMIONNETTE) and mat.accessible(point_id, hub_id, TYPE_CAMIONNETTE))


def resoudre_etape1(hub_id: str, lignes: list, vehicules: list, donnees, kappa_bar: float, env, stats,
                    coupes=()) -> dict:
    """PLNE de l'étape 1 pour un hub. Renvoie {"jours": {ligne_id: jour}, "y": set((vid, d, m)), "info": ...}.

    coupes : journées que l'étape 2 n'a pas pu servir en entier (voir run_M5), sous la forme
    {"instance", "groupes": [[ligne_id...] par visite], "max_visites", "vehicules": set(vid)}.
    Sans solution (licence, erreur, limite de temps sans solution) : aucune ligne affectée."""
    params, mat, points = donnees.params, donnees.matrices, donnees.points
    lignes = sorted(lignes, key=lambda l: l.ligne_id)
    vehicules = sorted(vehicules, key=lambda v: v.vehicule_id)
    D = {l.ligne_id: jours_possibles(l, points) for l in lignes}
    paires = paires_gardees(lignes, mat, hub_id, int(params["k_min_liens"]))
    par_id = {l.ligne_id: l for l in lignes}

    model = gp.Model(f"M5_etape1_{hub_id}", env=env)
    delta = {(l.ligne_id, d): model.addVar(vtype=GRB.BINARY, name=f"delta[{l.ligne_id},{d}]")
             for l in lignes for d in D[l.ligne_id]}
    n = {l.ligne_id: model.addVar(vtype=GRB.BINARY, name=f"n[{l.ligne_id}]") for l in lignes}
    jours_instances = sorted({(d, l.instance) for l in lignes for d in D[l.ligne_id]})
    y = {(v.vehicule_id, d, m): model.addVar(vtype=GRB.BINARY, name=f"y[{v.vehicule_id},{d},{m}]")
         for v in vehicules for (d, m) in jours_instances}
    gamma = {}
    for (l1, l2), s in paires.items():
        for d in sorted(set(D[l1]) & set(D[l2])):
            gamma[(l1, l2, d)] = model.addVar(vtype=GRB.BINARY, name=f"gamma[{l1},{l2},{d}]")

    F = {v.vehicule_id: v.cout_fixe_dt for v in vehicules}
    Q = {v.vehicule_id: v.capacite_kg for v in vehicules}
    pi = params["penalite_non_servi_M5_dt"]
    # M5 3.1 objectif : coûts fixes + pénalité - κ̄ · économies des paires gardées
    model.setObjective(
        gp.quicksum(F[vid] * var for (vid, d, m), var in y.items())
        + pi * gp.quicksum(n.values())
        - kappa_bar * gp.quicksum(paires[(l1, l2)] * var for (l1, l2, d), var in gamma.items()),
        GRB.MINIMIZE)

    # M5 3.1 une affectation ou non servie : sum_d delta + n = 1
    for l in lignes:
        model.addConstr(gp.quicksum(delta[l.ligne_id, d] for d in D[l.ligne_id]) + n[l.ligne_id] == 1,
                        name=f"affectation[{l.ligne_id}]")
    # M5 3.1 une tournée par véhicule et par jour : sum_m y_vdm <= 1
    for v in vehicules:
        for d in sorted({d for (d, m) in jours_instances}):
            vs = [y[v.vehicule_id, d, m] for m in ("collecte", "livraison") if (v.vehicule_id, d, m) in y]
            if len(vs) >= 2:
                model.addConstr(gp.quicksum(vs) <= 1, name=f"une_tournee[{v.vehicule_id},{d}]")
    seul4 = {l.ligne_id: point_4x4_seulement(mat, hub_id, l.point_id) for l in lignes}
    for (d, m) in jours_instances:
        ls = [l for l in lignes if l.instance == m and d in D[l.ligne_id]]
        # M5 3.1 capacité : sum q delta <= sum Q y
        model.addConstr(gp.quicksum(l.quantite_kg * delta[l.ligne_id, d] for l in ls)
                        <= gp.quicksum(Q[v.vehicule_id] * y[v.vehicule_id, d, m] for v in vehicules),
                        name=f"capacite[{d},{m}]")
        ls4 = [l for l in ls if seul4[l.ligne_id]]
        if ls4:
            # M5 3.1 capacité 4x4 : lignes « 4x4 seulement » <= capacité des 4x4
            model.addConstr(gp.quicksum(l.quantite_kg * delta[l.ligne_id, d] for l in ls4)
                            <= gp.quicksum(Q[v.vehicule_id] * y[v.vehicule_id, d, m]
                                           for v in vehicules if v.type_vehicule == TYPE_4X4),
                            name=f"capacite_4x4[{d},{m}]")
    # M5 3.1 liens gamma : gamma <= delta_l, gamma <= delta_l'
    for (l1, l2, d), var in gamma.items():
        model.addConstr(var <= delta[l1, d], name=f"gamma1[{l1},{l2},{d}]")
        model.addConstr(var <= delta[l2, d], name=f"gamma2[{l1},{l2},{d}]")

    # Retour de l'étape 2 : avec ces véhicules, au plus max_visites de ces visites tiennent dans une
    # journée. Horaires et trajets ne dépendent pas du jour : la limite vaut pour tous les jours, sinon la
    # journée trop chargée serait seulement déplacée. Un véhicule de plus lève la limite (vérifié ensuite).
    for k, c in enumerate(coupes):
        m = c["instance"]
        for d in sorted({d for (d, mm) in jours_instances if mm == m}):
            groupes = [lids for lids in c["groupes"] if all((l, d) in delta for l in lids)]
            if len(groupes) <= c["max_visites"]:
                continue
            presentes = []
            for g, lids in enumerate(groupes):
                if len(lids) == 1:
                    presentes.append(delta[lids[0], d])
                else:  # visite de plusieurs lignes : comptée si toutes ses lignes sont ce jour-là
                    z = model.addVar(lb=0.0, ub=1.0, name=f"coupe_visite[{k},{d},{g}]")
                    model.addConstr(z >= gp.quicksum(delta[l, d] for l in lids) - (len(lids) - 1))
                    presentes.append(z)
            autres = [y[v.vehicule_id, d, m] for v in vehicules if v.vehicule_id not in c["vehicules"]]
            model.addConstr(gp.quicksum(presentes) <= c["max_visites"]
                            + (len(presentes) - c["max_visites"]) * gp.quicksum(autres), name=f"coupe[{k},{d}]")

    info = optimiser(model, params, {"etape": 1, "hub_id": hub_id, "variante": "normal"}, stats)
    jours, ys = {}, set()
    if info["a_solution"]:
        for (lid, d), var in delta.items():
            if var.X > 0.5:
                jours[lid] = d
        for k, var in y.items():
            if var.X > 0.5:
                ys.add(k)
    model.dispose()
    return {"jours": jours, "y": ys, "info": info, "D": D, "lignes": par_id}
