"""Post-traitement (note M5 3.7) et indicateurs (note M5 §4).

- lignes de tournees.csv (rang 0 = départ du hub, dernière ligne = retour au hub) ;
- coût de détour de chaque visite (cout_reel_points.csv) ;
- raison de non-service (priorité jour_indisponible, acces, fraicheur, fenetre, capacite) ;
- KPI de kpi_M5.csv.
"""
from __future__ import annotations

import math

from .io_m5 import (Instance, Matrices, Vehicule, borne_fraicheur, cout_lien, evaluer_route, fenetre,
                    fmt, joindre)

RAISONS = ["jour_indisponible", "acces", "fraicheur", "fenetre", "capacite"]


def union_ordonnee(listes) -> list:
    out, vus = [], set()
    for ls in listes:
        for x in ls:
            if x not in vus:
                vus.add(x)
                out.append(x)
    return out


# ---------------------------------------------------------------------------
# tournees.csv (M5 3.7, 1.)
# ---------------------------------------------------------------------------
def lignes_tournee(semaine: int, inst: Instance, v: Vehicule, seq: list, ev: dict) -> list:
    rows = []
    noeuds = ev["noeuds"]
    for k, p in enumerate(noeuds):
        if 0 < k < len(noeuds) - 1:
            vi = inst.visite(p)
            lids = joindre(sorted(l.ligne_id for l in vi.lignes))
        else:
            lids = ""
        rows.append({"semaine": semaine, "jour": inst.jour, "hub_id": inst.hub_id, "vehicule_id": v.vehicule_id,
                     "instance": inst.instance, "rang": k, "point_id": p, "ligne_ids": lids,
                     "heure_arrivee_min": int(ev["heures"][k]), "charge_apres_kg": fmt(ev["charges"][k])})
    return rows


# ---------------------------------------------------------------------------
# Coût de détour (M5 3.7, 2.)
# ---------------------------------------------------------------------------
def couts_detour(inst: Instance, v: Vehicule, seq: list, mat: Matrices, params: dict) -> list:
    """Pour chaque visite i entre i- et i+ : coût(i-, i) + coût(i, i+) - coût(i-, i+)
    + part du coût fixe du véhicule au prorata des kg de la tournée.

    Charge réelle sur les liens de la tournée ; sur le lien hypothétique (i-, i+), charge que le
    véhicule porterait sans la visite i (hypotheses_codeur.md, H13)."""
    ev = evaluer_route(inst, v, seq, mat, params)
    noeuds, charges = ev["noeuds"], ev["charges"]
    qs = [inst.visite(p).q for p in seq]
    qtot = sum(qs)
    typ = v.type_matrice
    out = []
    for k in range(1, len(noeuds) - 1):
        im, i, ip = noeuds[k - 1], noeuds[k], noeuds[k + 1]
        c1 = cout_lien(v, im, i, charges[k - 1], mat, params)
        c2 = cout_lien(v, i, ip, charges[k], mat, params)
        if im == ip:
            c3 = 0.0
        elif mat.km(im, ip, typ) is None:
            c3 = c1 + c2  # pas de ligne dans matrices.csv : détour variable nul (H13)
        else:
            charge_sans_i = charges[k - 1] if inst.instance == "collecte" else charges[k]
            c3 = cout_lien(v, im, ip, charge_sans_i, mat, params)
        part = v.cout_fixe_dt * (qs[k - 1] / qtot if qtot > 0 else 1.0 / len(seq))
        out.append(c1 + c2 - c3 + part)
    return out


def lignes_cout_reel(semaine: int, inst: Instance, v: Vehicule, seq: list, mat, params, points) -> list:
    rows = []
    for p, cout in zip(seq, couts_detour(inst, v, seq, mat, params)):
        vi = inst.visite(p)
        ls = sorted(vi.lignes, key=lambda l: l.ligne_id)
        pt = points.get(p)
        rows.append({"semaine": semaine, "jour": inst.jour, "point_id": p, "hub_id": inst.hub_id,
                     "type_arret": joindre(union_ordonnee([[l.type_arret] for l in ls])),
                     "zone_id": pt.zone_id if pt is not None else "",
                     "ligne_ids": joindre(l.ligne_id for l in ls),
                     "commande_ids": joindre(union_ordonnee(l.commande_ids for l in ls)),
                     "quantite_kg": fmt(vi.q), "cout_detour_dt": fmt(cout, 2)})
    return rows


# ---------------------------------------------------------------------------
# Raison de non-service (M5 3.7, 3.)
# ---------------------------------------------------------------------------
def _vehicules_acces(ligne, vehicules_hub: list, mat) -> list:
    """Véhicules (disponibles, du hub) qui peuvent aller du hub au point et revenir."""
    hub, p = ligne.hub_id, ligne.point_id
    return [v for v in vehicules_hub
            if mat.accessible(hub, p, v.type_matrice) and mat.accessible(p, hub, v.type_matrice)]


def aller_retour_possible(ligne, a: int, b: int, vehicules_acces: list, donnees) -> bool:
    """Un véhicule au moins peut faire l'aller-retour direct hub -> point -> hub avec la fenêtre [a, b] :
    départ e_v, service du hub s_0, trajet arrondi, attente jusqu'à a, arrivée <= b, retour <= l_v (H12)."""
    mat, points = donnees.matrices, donnees.points
    hub, p = ligne.hub_id, ligne.point_id
    pt = points[p]
    hub_pt = points.get(hub)
    s0 = hub_pt.s if hub_pt is not None else 0
    if a > b:
        return False
    for v in vehicules_acces:
        typ = v.type_matrice
        Ti = max(a, v.heure_debut_min + s0 + mat.t(hub, p, typ))
        if Ti <= b and Ti + pt.s + mat.t(p, hub, typ) <= v.heure_fin_min:
            return True
    return False


def fraiche_impossible(ligne, vehicules_hub: list, donnees) -> bool:
    """Pré-contrôle de fraîcheur (décision de l'utilisatrice, H11) : vrai pour une collecte de plante
    fraîche qui ne peut pas être servie seule avec sa fenêtre [a_i, min(b_i, limite de fraîcheur)]
    (fenêtre vide, ou aucun aller-retour direct admissible, ou aucun accès)."""
    if borne_fraicheur(ligne, donnees.produits, donnees.params) is None:
        return False
    pt = donnees.points.get(ligne.point_id)
    if pt is None:
        return True
    a, b = fenetre(pt, [ligne], donnees.produits, donnees.params)
    return not aller_retour_possible(ligne, a, b, _vehicules_acces(ligne, vehicules_hub, donnees.matrices), donnees)


def raison_non_service(ligne, D: list, vehicules_hub: list, donnees, lignes_visite: list | None = None) -> str:
    """Première raison vraie dans l'ordre : jour_indisponible, acces, fraicheur, fenetre, sinon capacite.

    lignes_visite : lignes regroupées avec elle dans une visite de l'étape 2 (la fenêtre de la visite
    est alors celle utilisée, H12) ; par défaut la ligne seule."""
    lv = lignes_visite or [ligne]
    mat, points, params = donnees.matrices, donnees.points, donnees.params
    # jour_indisponible : D_l vide
    if not D:
        return "jour_indisponible"
    pt = points.get(ligne.point_id)
    # acces : aucun véhicule (disponible, du hub) ne peut aller du hub au point et revenir
    acc = _vehicules_acces(ligne, vehicules_hub, mat)
    if pt is None or not acc:
        return "acces"
    a, b = fenetre(pt, lv, donnees.produits, params)
    # fraicheur : la visite contient une collecte de plante fraîche et, avec la limite de fraîcheur,
    # sa fenêtre est vide ou l'aller-retour direct est impossible (décision de l'utilisatrice, H11)
    fraiche = any(borne_fraicheur(x, donnees.produits, params) is not None for x in lv)
    if fraiche and not aller_retour_possible(ligne, a, b, acc, donnees):
        return "fraicheur"
    # fenetre : aucun lien possible en temps (aucun aller-retour hub -> point -> hub admissible)
    if not aller_retour_possible(ligne, a, b, acc, donnees):
        return "fenetre"
    return "capacite"


def ligne_non_servi(semaine: int, ligne, raison: str) -> dict:
    return {"semaine": semaine, "ligne_id": ligne.ligne_id, "point_id": ligne.point_id, "hub_id": ligne.hub_id,
            "type_arret": ligne.type_arret, "produit_id": ligne.produit_id,
            "commande_ids": joindre(ligne.commande_ids), "quantite_kg": fmt(ligne.quantite_kg), "raison": raison}


# ---------------------------------------------------------------------------
# KPI (M5 §4)
# ---------------------------------------------------------------------------
def kpi(semaine: int, hubs: list, tournees: list, nb_non_servis: int, infos_etape2: list,
        temps_total_s: float) -> list:
    """tournees : liste de dicts {hub_id, jour, instance, vehicule (Vehicule), q_total, ev (evaluer_route)}.
    infos_etape2 : statistiques des modèles « normal » de l'étape 2 (avec cout_balayage)."""
    rows = []

    def ajoute(ind, elem, val, unite, nd=6):
        rows.append({"semaine": semaine, "indicateur": ind, "element_id": elem, "valeur": fmt(val, nd), "unite": unite})

    for h in hubs:
        th = [t for t in tournees if t["hub_id"] == h]
        ajoute("cout_total_dt", h, sum(t["ev"]["cout"] for t in th), "DT", 2)
    for h in hubs:
        th = [t for t in tournees if t["hub_id"] == h]
        ajoute("km_total", h, sum(t["ev"]["km"] for t in th), "km")
    ajoute("carburant_l", "", sum(t["ev"]["litres"] for t in tournees), "L")
    for h in hubs:
        ajoute("nb_vehicules_jour", h, len([t for t in tournees if t["hub_id"] == h]), "")
    par_v = {}
    for t in tournees:
        v = t["vehicule"]
        if v.capacite_kg > 0:
            par_v.setdefault(v.vehicule_id, []).append(t["q_total"] / v.capacite_kg)
    for vid in sorted(par_v):
        ajoute("taux_remplissage", vid, sum(par_v[vid]) / len(par_v[vid]), "0–1")
    ajoute("nb_arrets_non_servis", "", nb_non_servis, "")
    for inf in infos_etape2:
        if inf.get("a_solution") and inf.get("gap") is not None and math.isfinite(inf["gap"]):
            ajoute("mip_gap", f"{inf['hub_id']}-{inf['jour']}-{inf['instance']}", inf["gap"], "0–1")
    ajoute("temps_calcul_s", "", temps_total_s, "s", 3)
    cb = sum(inf["cout_balayage"] for inf in infos_etape2 if inf.get("a_solution") and inf.get("cout_balayage") is not None)
    cg = sum(inf["cout_solution_recalcule"] for inf in infos_etape2
             if inf.get("a_solution") and inf.get("cout_balayage") is not None)
    ajoute("ecart_vs_balayage", "", (cb - cg) / cb if cb > 0 else 0.0, "0–1")
    return rows
