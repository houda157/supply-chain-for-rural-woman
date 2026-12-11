"""M6 · Tarification (PLNE frais + PLM remises + PLNE commission).

Fin de semaine t : fixe les prix de la semaine t + 1 et en déduit la demande attendue.
Ordre des sous-modèles : A (frais) -> C (remises) -> B (commission).

Point d'entrée : run_M6(semaine). Lit et écrit uniquement dans data/ (voir Conventions §6).
"""
from __future__ import annotations

import itertools
from pathlib import Path

import gurobipy as gp
import pandas as pd
from gurobipy import GRB

DATA_DIR = Path("data")
EPS_DEPARTAGE = 1e-6  # départage des niveaux équivalents (plus bas niveau préféré)


# --------------------------------------------------------------------------- #
# Lecture / écriture
# --------------------------------------------------------------------------- #
def _lire(d: Path, nom: str, num: tuple[str, ...] = ()) -> pd.DataFrame:
    chemin = d / nom
    if not chemin.exists():
        raise FileNotFoundError(f"M6 : fichier d'entrée manquant : {chemin}")
    df = pd.read_csv(chemin, dtype=str, keep_default_na=False)
    for c in num:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    if "semaine" in df.columns:
        df["semaine"] = pd.to_numeric(df["semaine"]).astype(int)
    return df


def _ecrire_semaine(d: Path, nom: str, df_new: pd.DataFrame, semaine: int, colonnes: list[str]) -> None:
    """Fichier cumulatif : supprime les anciennes lignes `semaine`, ajoute les nouvelles."""
    chemin = d / nom
    if chemin.exists():
        ancien = pd.read_csv(chemin, dtype=str, keep_default_na=False)
        ancien = ancien[pd.to_numeric(ancien["semaine"]).astype(int) != semaine]
    else:
        ancien = pd.DataFrame(columns=colonnes)
    out = pd.concat([ancien[colonnes], df_new[colonnes].astype(str)], ignore_index=True)
    out.to_csv(chemin, index=False, encoding="utf-8")


def _liste(cellule: str) -> list[str]:
    return [s for s in str(cellule).split(";") if s != ""]


# --------------------------------------------------------------------------- #
# Prétraitement (section 2.2 et 3.1 de la note)
# --------------------------------------------------------------------------- #
def cout_livraison_par_zone(d: Path, t: int, zones: list[str], hub_de_zone: dict[str, str]) -> dict[str, float]:
    """c_z : coût réel moyen de livraison d'une commande individuelle de la zone z (semaine t)."""
    cmd = _lire(d, "commandes.csv", ("quantite_kg",))
    cmd = cmd[(cmd["semaine"] == t) & (cmd["type_commande"] == "individuelle")]
    zone_de_cmd = dict(zip(cmd["commande_id"], cmd["zone_id"]))

    pts = _lire(d, "cout_reel_points.csv", ("quantite_kg", "cout_detour_dt"))
    pts = pts[(pts["semaine"] == t) & (pts["type_arret"].isin(["livraison", "navette"]))]
    tro = _lire(d, "troncons_M4.csv", ("quantite_kg",))
    tro = tro[tro["semaine"] == t]
    tro_par_ligne = {l: g for l, g in tro.groupby("ligne_id")}

    cout_cmd: dict[str, float] = {}
    for _, v in pts.iterrows():
        if v["quantite_kg"] <= 0:
            continue
        k: dict[str, float] = {}  # k_omega : kg de la commande dans les lignes de la visite
        for lid in _liste(v["ligne_ids"]):
            if lid in tro_par_ligne:
                for _, tr in tro_par_ligne[lid].iterrows():
                    if tr["commande_id"] in zone_de_cmd:  # commandes individuelles seulement
                        k[tr["commande_id"]] = k.get(tr["commande_id"], 0.0) + tr["quantite_kg"]
        for oid, kg in k.items():
            cout_cmd[oid] = cout_cmd.get(oid, 0.0) + v["cout_detour_dt"] * kg / v["quantite_kg"]

    ext = _lire(d, "canaux_externes.csv", ("cout_dt",))
    ext = ext[ext["semaine"] == t]
    for _, e in ext.iterrows():
        if e["commande_id"] in zone_de_cmd:
            cout_cmd[e["commande_id"]] = cout_cmd.get(e["commande_id"], 0.0) + e["cout_dt"]

    total_z: dict[str, float] = {}
    nb_z: dict[str, int] = {}
    for oid, z in zone_de_cmd.items():
        total_z[z] = total_z.get(z, 0.0) + cout_cmd.get(oid, 0.0)
        nb_z[z] = nb_z.get(z, 0) + 1
    c = {z: total_z[z] / nb_z[z] for z in zones if nb_z.get(z, 0) > 0}

    # Zones sans commande : moyenne des zones de son hub, à défaut de toutes les zones
    moy_tout = sum(c.values()) / len(c) if c else 0.0
    for z in zones:
        if z not in c:
            voisines = [c[y] for y in c if hub_de_zone.get(y) == hub_de_zone.get(z)]
            c[z] = sum(voisines) / len(voisines) if voisines else moy_tout
    return c


def cout_collecte_semaine(d: Path, t: int) -> float:
    pts = _lire(d, "cout_reel_points.csv", ("cout_detour_dt",))
    pts = pts[(pts["semaine"] == t) & (pts["type_arret"] == "collecte")]
    return float(pts["cout_detour_dt"].sum())


# --------------------------------------------------------------------------- #
# Sous-modèles
# --------------------------------------------------------------------------- #
def _modele(nom: str, verbose: bool) -> gp.Model:
    m = gp.Model(nom)
    m.Params.OutputFlag = 1 if verbose else 0
    m.Params.MIPGap = 1e-9
    return m


def _optimal(m: gp.Model) -> bool:
    return m.Status == GRB.OPTIMAL


def resoudre_frais(zones, f, N, c, ecart_max, verbose=False):
    """Sous-modèle A (PLNE). f[o] : frais ; N[z,o] : nb de commandes ; c[z] : coût réel par commande.
    Retourne (niveau_par_zone, deficit_atteint)."""

    def construire(avec_equilibre: bool):
        m = _modele("M6_A_frais", verbose)
        x = m.addVars(zones, list(f), vtype=GRB.BINARY, name="x")
        m.addConstrs((x.sum(z, "*") == 1 for z in zones), name="un_niveau")
        fz = {z: gp.quicksum(f[o] * x[z, o] for o in f) for z in zones}
        for z, zp in itertools.permutations(zones, 2):
            m.addConstr(fz[z] - fz[zp] <= ecart_max, name=f"ecart_{z}_{zp}")
        marge = gp.quicksum((f[o] - c[z]) * N[z, o] * x[z, o] for z in zones for o in f)
        if avec_equilibre:
            m.addConstr(marge >= 0, name="equilibre")
            m.setObjective(gp.quicksum(f[o] * N[z, o] * x[z, o] for z in zones for o in f), GRB.MINIMIZE)
        else:
            m.setObjective(marge, GRB.MAXIMIZE)
        return m, x

    m, x = construire(True)
    m.optimize()
    deficit = False
    if not _optimal(m):
        m, x = construire(False)  # repli : on maximise la marge, sans équilibre
        m.optimize()
        deficit = True
    if not _optimal(m):
        raise RuntimeError("M6 sous-modèle A (frais) : aucune solution, même sans équilibre.")
    choix = {z: next(o for o in f if x[z, o].X > 0.5) for z in zones}
    return choix, deficit


def resoudre_remises(produits, rho, D, P, lam, vmax, E, budget, verbose=False):
    """Sous-modèle C (PLM). D[p,r] : demande avec remise r ; vmax[p] = max(0, A_p - G_p).
    Retourne (niveau_par_produit, ventes v, kg_peremption_ecoules e)."""
    m = _modele("M6_C_remises", verbose)
    u = m.addVars(produits, list(rho), vtype=GRB.BINARY, name="u")
    v = m.addVars(produits, lb=0.0, name="v")
    e = m.addVars(produits, lb=0.0, name="e")
    m.addConstrs((u.sum(p, "*") == 1 for p in produits), name="un_niveau")
    m.addConstrs((v[p] <= gp.quicksum(D[p, r] * u[p, r] for r in rho) for p in produits), name="demande")
    m.addConstrs((v[p] <= vmax[p] for p in produits), name="offre")
    cout_remises = gp.quicksum(rho[r] * P[p] * D[p, r] * u[p, r] for p in produits for r in rho)
    m.addConstr(cout_remises <= budget, name="budget")
    m.addConstrs((e[p] <= E[p] for p in produits), name="e_max")
    m.addConstrs((e[p] <= v[p] for p in produits), name="e_vendu")
    m.setObjective(
        gp.quicksum(P[p] * v[p] + lam[p] * e[p] for p in produits)
        - cout_remises
        - EPS_DEPARTAGE * gp.quicksum(rho[r] * u[p, r] for p in produits for r in rho),
        GRB.MAXIMIZE,
    )
    m.optimize()
    if not _optimal(m):
        raise RuntimeError("M6 sous-modèle C (remises) : aucune solution (le niveau de remise 0 devrait toujours exister).")
    choix = {p: next(r for r in rho if u[p, r].X > 0.5) for p in produits}
    return choix, {p: max(0.0, v[p].X) for p in produits}, {p: max(0.0, e[p].X) for p in produits}


def resoudre_commission(produits, tau, P, V, cout_a_couvrir, verbose=False):
    """Sous-modèle B (PLNE). V[p] = v*_p + G_p. Retourne (niveau_par_produit, deficit_atteint)."""

    def construire(avec_couverture: bool):
        m = _modele("M6_B_commission", verbose)
        w = m.addVars(produits, list(tau), vtype=GRB.BINARY, name="w")
        m.addConstrs((w.sum(p, "*") == 1 for p in produits), name="un_niveau")
        recette = gp.quicksum(tau[g] * P[p] * V[p] * w[p, g] for p in produits for g in tau)
        depart = EPS_DEPARTAGE * gp.quicksum(tau[g] * w[p, g] for p in produits for g in tau)
        if avec_couverture:
            m.addConstr(recette >= cout_a_couvrir, name="couverture")
            m.setObjective(recette + depart, GRB.MINIMIZE)
        else:
            m.setObjective(recette - depart, GRB.MAXIMIZE)
        return m, w

    m, w = construire(True)
    m.optimize()
    deficit = False
    if not _optimal(m):
        m, w = construire(False)
        m.optimize()
        deficit = True
    if not _optimal(m):
        raise RuntimeError("M6 sous-modèle B (commission) : aucune solution, même sans couverture.")
    return {p: next(g for g in tau if w[p, g].X > 0.5) for p in produits}, deficit


# --------------------------------------------------------------------------- #
# Programme principal
# --------------------------------------------------------------------------- #
def run_M6(semaine: int, data_dir: str | Path | None = None, verbose: bool = False):
    """Fixe les prix de la semaine `semaine` + 1. Retourne un dict de résultats, ou None si t + 1 n'existe pas."""
    d = Path(data_dir) if data_dir is not None else DATA_DIR
    t, t1 = int(semaine), int(semaine) + 1

    # -- Existence de la semaine t + 1 (3.1, point 3) -------------------------------------------
    dbase_all = _lire(d, "demande_base.csv", ("kg",))
    calendrier = _lire(d, "calendrier.csv", ("budget_promo_dt", "remise_max"))
    dbase = dbase_all[dbase_all["semaine"] == t1]
    cal = calendrier[calendrier["semaine"] == t1]
    if dbase.empty or cal.empty:
        print(f"M6 : la semaine {t1} n'existe pas dans les données, M6 ne tourne pas.")
        return None
    budget = float(cal["budget_promo_dt"].iloc[0])
    remise_max = float(cal["remise_max"].iloc[0])

    # -- Paramètres ------------------------------------------------------------------------------
    par = _lire(d, "parametres.csv", ("valeur",))
    par = dict(zip(par["cle"], par["valeur"]))
    for cle in ("kg_moyen_commande", "frais_max_dt", "ecart_frais_max_dt",
                "taux_commission_max", "frais_fixes_plateforme_dt_semaine"):
        if cle not in par:
            raise KeyError(f"M6 : paramètre manquant dans parametres.csv : {cle}")
    kg_moy = par["kg_moyen_commande"]

    # -- Ensembles -------------------------------------------------------------------------------
    aff = _lire(d, "affectation_zones.csv")
    zones = sorted(aff["zone_id"])
    hub_de_zone = dict(zip(aff["zone_id"], aff["hub_id"]))
    prod = _lire(d, "produits.csv", ("prix_catalogue_dt_kg", "valeur_perte_dt_kg"))
    produits = sorted(prod["produit_id"])
    P = dict(zip(prod["produit_id"], prod["prix_catalogue_dt_kg"]))
    lam = dict(zip(prod["produit_id"], prod["valeur_perte_dt_kg"]))

    # -- Niveaux de prix, interdits retirés (3.1, point 2) ---------------------------------------
    niv = _lire(d, "niveaux_prix.csv", ("valeur",))
    f = {r.niveau_id: r.valeur for r in niv[niv["type_prix"] == "frais"].itertuples() if r.valeur <= par["frais_max_dt"]}
    rho = {r.niveau_id: r.valeur for r in niv[niv["type_prix"] == "remise"].itertuples() if r.valeur <= remise_max}
    tau = {r.niveau_id: r.valeur for r in niv[niv["type_prix"] == "commission"].itertuples()
           if r.valeur <= par["taux_commission_max"]}
    for nom, niveaux in (("frais", f), ("remise", rho), ("commission", tau)):
        if not niveaux:
            raise ValueError(f"M6 : aucun niveau de {nom} autorisé après application des plafonds.")

    rf = _lire(d, "reponse_frais.csv", ("coef_demande",))
    kF = {(r.zone_id, r.niveau_frais_id): r.coef_demande for r in rf.itertuples()}
    rr = _lire(d, "reponse_remise.csv", ("coef_demande",))
    kR = {(r.produit_id, r.niveau_remise_id): r.coef_demande for r in rr.itertuples()}
    manquants = [(z, o) for z in zones for o in f if (z, o) not in kF] + \
                [(p, r) for p in produits for r in rho if (p, r) not in kR]
    if manquants:
        raise KeyError(f"M6 : coefficients de réponse de la demande manquants : {manquants[:5]}...")

    # -- Coûts réels de la semaine t -------------------------------------------------------------
    c = cout_livraison_par_zone(d, t, zones, hub_de_zone)
    C_col = cout_collecte_semaine(d, t)

    # -- Demande de la semaine t + 1 -------------------------------------------------------------
    base = {(r.zone_id, r.produit_id): r.kg for r in dbase.itertuples()}
    base_zone = {z: sum(kg for (zz, _), kg in base.items() if zz == z) for z in zones}
    N = {(z, o): base_zone[z] / kg_moy * kF[z, o] for z in zones for o in f}

    # -- Disponible, péremption, commandes groupées (semaine t + 1) -------------------------------
    off = _lire(d, "offres.csv", ("kg_declares",))
    off = off[off["semaine"] == t1].groupby("produit_id")["kg_declares"].sum()
    sh = _lire(d, "stock_hubs.csv", ("kg",))
    sh = sh[sh["semaine"] == t1].groupby("produit_id")["kg"].sum()
    sp = _lire(d, "stock_peremption.csv", ("kg",))
    sp = sp[sp["semaine"] == t1].groupby("produit_id")["kg"].sum()
    cg = _lire(d, "commandes_groupees.csv", ("quantite_kg",))
    cg = cg[cg["semaine"] == t1].groupby("produit_id")["quantite_kg"].sum()
    A = {p: float(off.get(p, 0.0) + sh.get(p, 0.0)) for p in produits}
    E = {p: float(sp.get(p, 0.0)) for p in produits}
    G = {p: float(cg.get(p, 0.0)) for p in produits}
    vmax = {p: max(0.0, A[p] - G[p]) for p in produits}

    # -- A · frais --------------------------------------------------------------------------------
    o_star, deficit_A = resoudre_frais(zones, f, N, c, par["ecart_frais_max_dt"], verbose)
    recette_frais = sum(f[o_star[z]] * N[z, o_star[z]] for z in zones)
    cout_prevu = sum(c[z] * N[z, o_star[z]] for z in zones)
    deficit_frais = max(0.0, cout_prevu - recette_frais) if deficit_A else 0.0

    # -- C · remises (demande après frais) --------------------------------------------------------
    D = {(p, r): sum(base.get((z, p), 0.0) * kF[z, o_star[z]] for z in zones) * kR[p, r]
         for p in produits for r in rho}
    r_star, v_star, e_star = resoudre_remises(produits, rho, D, P, lam, vmax, E, budget, verbose)
    budget_utilise = sum(rho[r_star[p]] * P[p] * D[p, r_star[p]] for p in produits)

    # -- B · commission (sur tous les kg vendus, groupées comprises) -----------------------------
    V = {p: v_star[p] + G[p] for p in produits}
    g_star, deficit_B = resoudre_commission(
        produits, tau, P, V, C_col + par["frais_fixes_plateforme_dt_semaine"], verbose)
    recette_comm = sum(tau[g_star[p]] * P[p] * V[p] for p in produits)
    deficit_comm = max(0.0, C_col + par["frais_fixes_plateforme_dt_semaine"] - recette_comm) if deficit_B else 0.0

    # -- Post-traitement : demande attendue et prix ------------------------------------------------
    att = pd.DataFrame([
        {"semaine": t1, "zone_id": z, "produit_id": p,
         "kg": round(kg * kF[z, o_star[z]] * kR[p, r_star[p]], 4)}
        for (z, p), kg in sorted(base.items()) if z in o_star and p in r_star
    ])
    prix = pd.DataFrame(
        [{"semaine": t1, "type_prix": "frais", "element_id": z, "niveau_id": o_star[z], "valeur": f[o_star[z]]}
         for z in zones]
        + [{"semaine": t1, "type_prix": "remise", "element_id": p, "niveau_id": r_star[p], "valeur": rho[r_star[p]]}
           for p in produits]
        + [{"semaine": t1, "type_prix": "commission", "element_id": p, "niveau_id": g_star[p], "valeur": tau[g_star[p]]}
           for p in produits]
    )
    _ecrire_semaine(d, "prix_semaine.csv", prix, t1, ["semaine", "type_prix", "element_id", "niveau_id", "valeur"])
    _ecrire_semaine(d, "demande_attendue.csv", att, t1, ["semaine", "zone_id", "produit_id", "kg"])

    # -- KPI (semaine = t : semaine du cycle qui vient de se terminer) ----------------------------
    lignes = [("cout_livraison_reel_commande", z, round(c[z], 2), "DT") for z in zones]
    lignes += [
        ("recette_frais_prevue", "", round(recette_frais, 2), "DT"),
        ("deficit_frais", "", round(deficit_frais, 2), "DT"),
        ("cout_collecte_semaine", "", round(C_col, 2), "DT"),
        ("recette_commission_prevue", "", round(recette_comm, 2), "DT"),
        ("deficit_commission", "", round(deficit_comm, 2), "DT"),
        ("budget_promo_utilise", "", round(budget_utilise, 2), "DT"),
    ]
    lignes += [("kg_peremption_ecoules", p, round(e_star[p], 4), "kg") for p in produits]
    lignes.append(("demande_attendue_totale", "", round(float(att["kg"].sum()), 4), "kg"))
    kpi = pd.DataFrame(lignes, columns=["indicateur", "element_id", "valeur", "unite"])
    kpi.insert(0, "semaine", t)
    _ecrire_semaine(d, "kpi_M6.csv", kpi, t, ["semaine", "indicateur", "element_id", "valeur", "unite"])

    return {"frais": o_star, "remise": r_star, "commission": g_star, "c_z": c, "C_col": C_col,
            "N": N, "D": D, "v": v_star, "e": e_star, "V": V,
            "deficit_frais": deficit_frais, "deficit_commission": deficit_comm}


if __name__ == "__main__":
    import sys

    run_M6(int(sys.argv[1]) if len(sys.argv) > 1 else 1, verbose=False)