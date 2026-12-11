"""Simulateur (note M5 §6, test 1) : rejoue chaque tournée de tournees.csv sans Gurobi.

simuler(data_dir, semaine) -> liste de violations
{"type", "jour", "hub_id", "vehicule_id", "point_id", "detail"} (vide si tout va bien).

Il ne réutilise du code de M5 que la lecture des fichiers d'entrée ; les règles sont réécrites ici.
"""
from __future__ import annotations

import math
import os

import pandas as pd

from .io_m5 import (MINUTES_PAR_HEURE, charger_donnees, entier, flottant, liste)

TOL = 1e-6


def _lire_sortie(chemin: str, semaine: int) -> pd.DataFrame:
    if not os.path.exists(chemin):
        return pd.DataFrame()
    df = pd.read_csv(chemin, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    if df.empty:
        return df
    return df[df["semaine"].map(lambda s: entier(s, None)) == semaine].copy()


def simuler(data_dir: str, semaine: int) -> list:
    don = charger_donnees(data_dir, semaine)
    params, mat, points = don.params, don.matrices, don.points
    flotte = {v.vehicule_id: v for v in don.flotte_complete}
    lignes = {l.ligne_id: l for l in don.lignes}
    tour = _lire_sortie(os.path.join(data_dir, "tournees.csv"), semaine)
    ns = _lire_sortie(os.path.join(data_dir, "non_servis_M5.csv"), semaine)
    viol = []

    def ajoute(typ, jour, hub, vid, pid, detail):
        viol.append({"type": typ, "jour": jour, "hub_id": hub, "vehicule_id": vid, "point_id": pid, "detail": detail})

    servies = {}
    if not tour.empty:
        tour["jour_i"] = tour["jour"].map(entier)
        tour["rang_i"] = tour["rang"].map(entier)
        # une seule tournée (donc une seule instance) par véhicule et par jour
        for (jour, vid), g in tour.groupby(["jour_i", "vehicule_id"]):
            cles = g[["hub_id", "instance"]].drop_duplicates()
            if len(cles) > 1:
                ajoute("plusieurs_tournees_jour", jour, ";".join(sorted(set(g["hub_id"]))), vid, "",
                       f"{len(cles)} tournées (hub, instance) le même jour")
            if g["rang_i"].duplicated().any():
                ajoute("plusieurs_tournees_jour", jour, g["hub_id"].iloc[0], vid, "", "rangs en double")
        for (jour, hub, vid, inst), g in tour.groupby(["jour_i", "hub_id", "vehicule_id", "instance"]):
            g = g.sort_values("rang_i")
            v = flotte.get(vid)
            if v is None:
                ajoute("vehicule_inconnu", jour, hub, vid, "", "absent de flotte.csv")
                continue
            if v.disponible != 1:
                ajoute("vehicule_indisponible", jour, hub, vid, "", "disponible = 0")
            if v.hub_id != hub:
                ajoute("vehicule_autre_hub", jour, hub, vid, "", f"véhicule du hub {v.hub_id}")
            if inst not in ("collecte", "livraison"):
                ajoute("instance_inconnue", jour, hub, vid, "", inst)
            typ = "camionnette" if v.type_vehicule == "location" else v.type_vehicule
            rows = list(g.itertuples(index=False))
            if [entier(r.rang) for r in rows] != list(range(len(rows))):
                ajoute("rangs", jour, hub, vid, "", "rangs non consécutifs depuis 0")
            if len(rows) < 3:
                ajoute("tournee_vide", jour, hub, vid, "", "moins de 3 lignes (départ, visite, retour)")
            for k in (0, len(rows) - 1):
                if rows[k].point_id != hub or rows[k].ligne_ids.strip():
                    ajoute("depart_retour_hub", jour, hub, vid, rows[k].point_id, f"rang {k} doit être le hub sans ligne")
            heures = [entier(r.heure_arrivee_min) for r in rows]
            charges = [flottant(r.charge_apres_kg, 0.0) for r in rows]
            if heures[0] < v.heure_debut_min:
                ajoute("depart_trop_tot", jour, hub, vid, hub, f"{heures[0]} < heure_debut_min {v.heure_debut_min}")
            if heures[-1] > v.heure_fin_min:
                ajoute("retour_trop_tard", jour, hub, vid, hub, f"{heures[-1]} > heure_fin_min {v.heure_fin_min}")
            # quantités des visites
            qs = []
            for k, r in enumerate(rows):
                if k == 0 or k == len(rows) - 1:
                    qs.append(0.0)
                    continue
                lids = liste(r.ligne_ids)
                if not lids:
                    ajoute("visite_sans_ligne", jour, hub, vid, r.point_id, "ligne_ids vide")
                q = 0.0
                for lid in lids:
                    servies[lid] = servies.get(lid, 0) + 1
                    l = lignes.get(lid)
                    if l is None:
                        ajoute("ligne_inconnue", jour, hub, vid, r.point_id, lid)
                        continue
                    q += l.quantite_kg
                    if l.hub_id != hub:
                        ajoute("ligne_autre_hub", jour, hub, vid, r.point_id, f"{lid} du hub {l.hub_id}")
                    if ("collecte" if l.type_arret == "collecte" else "livraison") != inst:
                        ajoute("ligne_autre_instance", jour, hub, vid, r.point_id, f"{lid} ({l.type_arret}) dans {inst}")
                    if l.point_id != r.point_id:
                        ajoute("ligne_autre_point", jour, hub, vid, r.point_id, f"{lid} est au point {l.point_id}")
                    if not (l.jour_min <= jour <= l.jour_max):
                        ajoute("jour_hors_fenetre", jour, hub, vid, r.point_id, f"{lid} : [{l.jour_min}, {l.jour_max}]")
                    pt = points.get(l.point_id)
                    if pt is None or jour not in pt.jours:
                        ajoute("jour_indisponible", jour, hub, vid, r.point_id, f"{lid} : jour {jour} hors jours_disponibles")
                qs.append(q)
            # charges
            c = 0.0 if inst == "collecte" else sum(qs)
            for k, r in enumerate(rows):
                if inst == "collecte":
                    c += qs[k]
                else:
                    c -= qs[k]
                if abs(charges[k] - c) > 1e-4:
                    ajoute("charge_incoherente", jour, hub, vid, r.point_id, f"rang {k} : {charges[k]} au lieu de {c}")
                if charges[k] > v.capacite_kg + TOL or charges[k] < -TOL:
                    ajoute("capacite", jour, hub, vid, r.point_id, f"charge {charges[k]} / capacité {v.capacite_kg}")
            # liens, heures, fenêtres
            hub_pt = points.get(hub)
            for k in range(1, len(rows)):
                i, j = rows[k - 1].point_id, rows[k].point_id
                ligne_m = mat.ligne(i, j, typ)
                if ligne_m is None or not ligne_m[3]:
                    ajoute("acces", jour, hub, vid, j, f"lien {i}->{j} inaccessible pour {typ}")
                    continue
                t = 0 if i == j else int(math.ceil(ligne_m[1] - 1e-9))
                if k - 1 == 0:
                    s_i = hub_pt.s if hub_pt is not None else 0
                else:
                    s_i = points[i].s if i in points else 0
                if heures[k] < heures[k - 1] + s_i + t:
                    ajoute("temps", jour, hub, vid, j,
                           f"arrivée {heures[k]} < {heures[k - 1]} + service {s_i} + trajet {t}")
            for k in range(1, len(rows) - 1):
                r = rows[k]
                pt = points.get(r.point_id)
                if pt is None:
                    ajoute("point_inconnu", jour, hub, vid, r.point_id, "absent de points.csv")
                    continue
                b = float(pt.b)
                for lid in liste(r.ligne_ids):
                    l = lignes.get(lid)
                    if l is not None and l.type_arret == "collecte" and l.plante_fraiche == 1:
                        delai = don.produits.get(l.produit_id)
                        if delai is not None:
                            b = min(b, params["heure_cueillette_min"] + MINUTES_PAR_HEURE * delai)
                if heures[k] < pt.a or heures[k] > b + TOL:
                    ajoute("fenetre", jour, hub, vid, r.point_id, f"arrivée {heures[k]} hors [{pt.a}, {b}]")
    for lid, n in servies.items():
        if n > 1:
            l = lignes.get(lid)
            ajoute("ligne_servie_plusieurs_fois", None, l.hub_id if l else "", "", l.point_id if l else "", f"{lid} servie {n} fois")
    non_servies = set(ns["ligne_id"]) if not ns.empty else set()
    for lid, l in lignes.items():
        if lid in servies and lid in non_servies:
            ajoute("ligne_servie_et_non_servie", None, l.hub_id, "", l.point_id, lid)
        if lid not in servies and lid not in non_servies:
            ajoute("ligne_ni_servie_ni_non_servie", None, l.hub_id, "", l.point_id, lid)
    return viol
