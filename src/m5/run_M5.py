"""Point d'entrée de M5 : run_M5(semaine, data_dir).

Lit les entrées de data_dir (note M5 §2.1), résout l'étape 1 (un PLNE par hub) puis l'étape 2
(un VRPTW par (hub, jour, instance)), écrit les sorties de la semaine (note M5 §4) dans data_dir.

Ligne de commande : python -m m5.run_M5 <semaine> <data_dir> [--sans-filtre] [--verifier-balayage-fixe]
"""
from __future__ import annotations

import argparse
import os
import time

from .balayage import balayage
from .etape1_jours import resoudre_etape1, nouvel_env
from .etape2_vrptw import construire_instance, resoudre_vrptw
from .filtre_graphe import charger_graphe, groupes_vallees, liens_gardes, visites_valides
from .io_m5 import INSTANCES, charger_donnees, ecrire_cumulatif, evaluer_route, jours_possibles
from .post_traitement import (fraiche_impossible, kpi, ligne_non_servi, lignes_cout_reel, lignes_tournee,
                              raison_non_service)


def run_M5(semaine: int, data_dir: str = "data", *, sans_filtre: bool = False,
           verifier_balayage_fixe: bool = False, stats: list | None = None) -> None:
    debut = time.time()
    semaine = int(semaine)
    don = charger_donnees(data_dir, semaine)
    params, mat, points = don.params, don.matrices, don.points
    print(f"[M5] semaine {semaine} : {len(don.lignes)} lignes, {len(don.vehicules)} véhicules disponibles")

    hubs = sorted({l.hub_id for l in don.lignes} | {v.hub_id for v in don.vehicules})
    veh_hub = {h: [v for v in don.vehicules if v.hub_id == h] for h in hubs}
    # κ̄ = coût au km moyen des véhicules (disponibles) (M5 3.1 ; hypotheses_codeur.md H4)
    kappa_bar = (sum(v.cout_km_dt for v in don.vehicules) / len(don.vehicules)) if don.vehicules else 0.0
    D = {l.ligne_id: jours_possibles(l, points) for l in don.lignes}
    # Pré-contrôle de fraîcheur avant l'étape 1 (décision de l'utilisatrice du 2026-12-10, H11) :
    # une collecte de plante fraîche impossible seule avec sa limite de fraîcheur est non servie tout
    # de suite (raison selon la priorité : jour_indisponible, acces, sinon fraicheur) et ne prend ni
    # jour ni capacité ; les lignes sèches du même point continuent avec leur fenêtre normale.
    retirees = {}
    for l in don.lignes:
        vh = veh_hub.get(l.hub_id, [])
        if fraiche_impossible(l, vh, don):
            retirees[l.ligne_id] = raison_non_service(l, D[l.ligne_id], vh, don)
    if retirees:
        print(f"[M5] pré-contrôle de fraîcheur : {len(retirees)} lignes fraîches non servies {sorted(retirees)}")
    inconnus = sorted({l.point_id for l in don.lignes if l.point_id not in points})
    if inconnus:
        print(f"[M5] avertissement : points absents de points.csv (lignes non servies) : {inconnus}")

    env = nouvel_env() if don.lignes else None
    tournees, rows_tournees, rows_cout, infos2 = [], [], [], []
    servies = set()
    groupe_visite = {}  # ligne_id -> lignes de sa visite à l'étape 2
    graphe = None
    graphe_charge = False
    try:
        for h in hubs:
            lignes_h = [l for l in don.lignes if l.hub_id == h and l.ligne_id not in retirees]
            if not lignes_h:
                continue
            # ---------------- Étape 1 (M5 3.1)
            r1 = resoudre_etape1(h, lignes_h, veh_hub[h], don, kappa_bar, env, stats)
            jours, ys = r1["jours"], r1["y"]
            # ---------------- Étape 2 (M5 3.2 à 3.5), une instance par (hub, jour, type)
            cles = sorted({(jours[l.ligne_id], l.instance) for l in lignes_h if l.ligne_id in jours},
                          key=lambda k: (k[0], INSTANCES.index(k[1])))
            for (d, m) in cles:
                ls = [l for l in lignes_h if jours.get(l.ligne_id) == d and l.instance == m]
                vehs = [v for v in veh_hub[h] if (v.vehicule_id, d, m) in ys]
                inst = construire_instance(h, d, m, ls, vehs, don)
                for vi in inst.visites:
                    for l in vi.lignes:
                        groupe_visite[l.ligne_id] = vi.lignes
                if not vehs:
                    print(f"[M5] {h} jour {d} {m} : aucun véhicule affecté, {len(inst.visites)} visites non servies")
                    continue
                if not graphe_charge and not sans_filtre:
                    graphe, graphe_charge = charger_graphe(data_dir, points), True
                pids = [vi.point_id for vi in visites_valides(inst)]
                vallees = [] if sans_filtre else groupes_vallees(graphe, h, pids)
                liens, nb_g, nb_p = {}, 0, 0
                for typ in sorted({v.type_matrice for v in vehs}):
                    g, p = liens_gardes(inst, typ, mat, params, vallees, sans_filtre)
                    liens[typ] = g
                    nb_g += len(g)
                    nb_p += len(p)
                bal = balayage(inst, mat, params, points)
                ctx = {"etape": 2, "hub_id": h, "jour": d, "instance": m, "variante": "normal",
                       "nb_liens_gardes": nb_g, "nb_liens_possibles": nb_p, "cout_balayage": bal["cout"]}
                r2 = resoudre_vrptw(inst, liens, mat, params, env, stats, ctx)
                infos2.append(r2["info"])
                if verifier_balayage_fixe:
                    # Test 4 de la note : solution du balayage fixée dans le modèle (liens du balayage ajoutés)
                    liens_f = {typ: set(s) for typ, s in liens.items()}
                    vpar = {v.vehicule_id: v for v in vehs}
                    for vid, arcs in bal["arcs"].items():
                        liens_f.setdefault(vpar[vid].type_matrice, set()).update(arcs)
                    ctx_f = dict(ctx, variante="balayage_fixe",
                                 nb_liens_gardes=sum(len(s) for s in liens_f.values()))
                    resoudre_vrptw(inst, liens_f, mat, params, env, stats, ctx_f, fixer=bal["arcs"])
                vpar = {v.vehicule_id: v for v in vehs}
                for vid in sorted(r2["routes"]):
                    seq = r2["routes"][vid]
                    v = vpar[vid]
                    ev = evaluer_route(inst, v, seq, mat, params, r2["t0"][vid])
                    rows_tournees.extend(lignes_tournee(semaine, inst, v, seq, ev))
                    rows_cout.extend(lignes_cout_reel(semaine, inst, v, seq, mat, params, points))
                    tournees.append({"hub_id": h, "jour": d, "instance": m, "vehicule": v, "ev": ev,
                                     "q_total": sum(inst.visite(p).q for p in seq)})
                    for p in seq:
                        servies.update(l.ligne_id for l in inst.visite(p).lignes)
    finally:
        if env is not None:
            env.dispose()

    # ---------------- Non servis (M5 3.7, 3.) : étape 1 (n = 1) et étape 2 (o = 1)
    rows_ns = []
    for l in sorted(don.lignes, key=lambda l: l.ligne_id):
        if l.ligne_id in retirees:
            rows_ns.append(ligne_non_servi(semaine, l, retirees[l.ligne_id]))
        elif l.ligne_id not in servies:
            rows_ns.append(ligne_non_servi(semaine, l, raison_non_service(l, D[l.ligne_id], veh_hub.get(l.hub_id, []), don,
                                                                       groupe_visite.get(l.ligne_id))))

    rows_tournees.sort(key=lambda r: (r["jour"], r["hub_id"], r["vehicule_id"], r["rang"]))
    rows_cout.sort(key=lambda r: (r["jour"], r["hub_id"], r["point_id"]))
    ecrire_cumulatif(os.path.join(data_dir, "tournees.csv"), "tournees.csv", semaine, rows_tournees)
    ecrire_cumulatif(os.path.join(data_dir, "non_servis_M5.csv"), "non_servis_M5.csv", semaine, rows_ns)
    ecrire_cumulatif(os.path.join(data_dir, "cout_reel_points.csv"), "cout_reel_points.csv", semaine, rows_cout)
    # temps_calcul_s : de la lecture à l'écriture des trois sorties ci-dessus (H15) ; seule l'écriture
    # de kpi_M5.csv, qui contient la valeur, n'est pas comptée
    duree = time.time() - debut
    rows_kpi = kpi(semaine, hubs, tournees, len(rows_ns), infos2, duree)
    ecrire_cumulatif(os.path.join(data_dir, "kpi_M5.csv"), "kpi_M5.csv", semaine, rows_kpi)
    print(f"[M5] semaine {semaine} terminée en {duree:.1f} s : {len(tournees)} tournées, "
          f"{len(servies)} lignes servies, {len(rows_ns)} non servies")


def main(argv=None):
    ap = argparse.ArgumentParser(description="M5 · Tournées de la flotte propre")
    ap.add_argument("semaine", type=int)
    ap.add_argument("data_dir", nargs="?", default="data")
    ap.add_argument("--sans-filtre", action="store_true")
    ap.add_argument("--verifier-balayage-fixe", action="store_true")
    a = ap.parse_args(argv)
    run_M5(a.semaine, a.data_dir, sans_filtre=a.sans_filtre, verifier_balayage_fixe=a.verifier_balayage_fixe)


if __name__ == "__main__":
    main()
