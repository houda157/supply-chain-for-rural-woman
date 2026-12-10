"""
Module M2 · Affectation des commandes (PL)
==========================================

Chaque semaine, M2 décide d'où vient chaque kg commandé : d'une productrice
ou du stock d'un hub. Il sert toutes les commandes au moindre coût logistique
estimé, répartit les ventes équitablement entre productrices et écoule en
priorité le stock proche de la péremption.

Fonction d'entrée imposée par les conventions du projet : ``run_M2(semaine)``.
Elle lit ses fichiers dans ``data/``, résout, et écrit uniquement ses propres
fichiers de sortie : affectations_M2.csv, offre_restante.csv, quota_restant.csv,
non_servis_M2.csv et kpi_M2.csv.

Structure du fichier
--------------------
1. charger()               lecture des CSV et des paramètres
2. construire_unites()     unités de demande k (commandes groupées + (zone, produit))
3. selectionner_sources()  prétraitement : hubs retenus et sources éligibles E(k)
4. cout_source()           coût estimé c_{s,k}
5. resoudre()              modèle Gurobi (PL) : variables, objectif, contraintes
6. repartir_individuelles()post-traitement : retour aux commandes individuelles
7. ecrire_sorties()        fichiers de sortie et KPI
8. run_M2()                orchestration
"""

from __future__ import annotations

import math
from collections import defaultdict
from pathlib import Path
from types import SimpleNamespace

import gurobipy as gp
import pandas as pd
from gurobipy import GRB

EPS = 1e-6

# Paramètres lus dans parametres.csv (aucune valeur codée en dur : Conventions §4.9)
CLES_PARAMETRES = [
    "s_max",
    "alpha_max",
    "lambda_equite_dt",
    "rho_marge_offre",
    "n_max_hubs_demande",
    "bonus_peremption_dt_kg",
    "penalite_non_servi_dt_kg",
    "cout_manutention_hub_dt_kg",
]

COLONNES_AFFECTATIONS = [
    "semaine", "commande_id", "source_type", "source_id", "hub_source_id",
    "produit_id", "classe_age", "quantite_kg",
]
COLONNES_OFFRE_RESTANTE = ["semaine", "productrice_id", "produit_id", "kg_restant"]
COLONNES_QUOTA_RESTANT = ["semaine", "zone_cueillette_id", "produit_id", "quota_restant_kg"]
COLONNES_NON_SERVIS = ["semaine", "commande_id", "kg_non_servis", "raison"]
COLONNES_KPI = ["semaine", "indicateur", "element_id", "valeur", "unite"]

# Une source est un tuple :
#   ("P", productrice_id, produit_id)            -> offre d'une productrice
#   ("S", hub_id, produit_id, classe_age)        -> stock d'un hub


# --------------------------------------------------------------------------- #
# 1. Lecture des données
# --------------------------------------------------------------------------- #
def _lire(dossier: Path, nom: str, semaine: int | None = None, obligatoire: bool = True) -> pd.DataFrame:
    chemin = dossier / nom
    if not chemin.exists():
        if obligatoire:
            raise FileNotFoundError(f"M2 : fichier d'entrée introuvable : {chemin}")
        return pd.DataFrame()
    df = pd.read_csv(chemin)
    if semaine is not None and "semaine" in df.columns:
        df = df[df["semaine"] == semaine]
    return df


def charger(semaine: int, data_dir: str | Path, params_override: dict | None = None) -> SimpleNamespace:
    """Lit tous les fichiers d'entrée de M2 pour la semaine donnée."""
    d = Path(data_dir)
    D = SimpleNamespace(semaine=semaine)

    par = _lire(d, "parametres.csv")
    D.param = dict(zip(par["cle"], par["valeur"].astype(float)))
    if params_override:
        D.param.update(params_override)
    manquants = [c for c in CLES_PARAMETRES if c not in D.param]
    if manquants:
        raise KeyError(f"M2 : paramètres absents de parametres.csv : {manquants}")

    D.commandes = _lire(d, "commandes.csv", semaine)
    offres = _lire(d, "offres.csv", semaine)
    D.offres_lignes = offres  # toutes les lignes (même nulles), pour offre_restante.csv
    D.offre = {(r.productrice_id, r.produit_id): float(r.kg_declares) for r in offres.itertuples()}

    grades = _lire(d, "grades.csv")
    D.grade = {(r.productrice_id, r.produit_id): int(r.grade) for r in grades.itertuples()}

    quotas = _lire(d, "quotas.csv", semaine)
    D.quotas_lignes = quotas
    D.quota = {(r.zone_cueillette_id, r.produit_id): float(r.quota_kg) for r in quotas.itertuples()}

    stock = _lire(d, "stock_hubs.csv", semaine, obligatoire=False)
    D.stock = {}
    for r in stock.itertuples():
        if float(r.kg) > EPS:
            D.stock[(r.hub_id, r.produit_id, int(r.classe_age))] = float(r.kg)

    points = _lire(d, "points.csv")
    prods = points[points["type_point"] == "productrice"]
    D.zone_cueillette = {r.point_id: r.zone_cueillette_id for r in prods.itertuples()}

    produits = _lire(d, "produits.csv")
    D.produit = {
        r.produit_id: {
            "categorie": r.categorie,
            "stockable": int(r.stockable),
            "duree_vie": int(r.duree_vie_semaines),
        }
        for r in produits.itertuples()
    }

    hubs = _lire(d, "hubs.csv")
    D.hubs = list(hubs["hub_id"])
    D.accepte = {
        r.hub_id: {
            "frais": bool(r.accepte_frais),
            "seche": bool(r.accepte_seche),
            "fini": bool(r.accepte_fini),
        }
        for r in hubs.itertuples()
    }

    D.hub_prod = {r.productrice_id: r.hub_id for r in _lire(d, "affectation_productrices.csv").itertuples()}
    D.hub_zone = {r.zone_id: r.hub_id for r in _lire(d, "affectation_zones.csv").itertuples()}

    D.c_col = {r.productrice_id: float(r.cout_dt_kg) for r in _lire(d, "couts_collecte.csv", semaine).itertuples()}
    D.c_liv = {(r.hub_id, r.zone_id): float(r.cout_dt_kg) for r in _lire(d, "couts_livraison.csv", semaine).itertuples()}
    D.c_nav = {
        (r.hub_origine_id, r.hub_destination_id): (float(r.cout_dt_kg), int(r.delai_jours))
        for r in _lire(d, "couts_navette.csv", semaine).itertuples()
    }

    # Index pratiques : productrices et stocks d'un (hub, produit)
    D.prod_par_hub = defaultdict(list)
    for (i, p), kg in D.offre.items():
        if kg > EPS and i in D.hub_prod:
            D.prod_par_hub[(D.hub_prod[i], p)].append(i)
    D.stock_par_hub = defaultdict(list)
    for (h, p, a) in D.stock:
        D.stock_par_hub[(h, p)].append(a)
    return D


# --------------------------------------------------------------------------- #
# 2. Unités de demande
# --------------------------------------------------------------------------- #
def construire_unites(D: SimpleNamespace) -> list[dict]:
    """Une unité par commande groupée, une par (zone, produit) pour les individuelles."""
    unites = []
    cmd = D.commandes
    if cmd.empty:
        return unites
    for r in cmd[cmd["type_commande"] == "groupee"].itertuples():
        unites.append({
            "id": r.commande_id, "type": "groupee", "produit": r.produit_id, "zone": r.zone_id,
            "D": float(r.quantite_kg), "g": int(r.grade_min), "commandes": [r],
        })
    ind = cmd[cmd["type_commande"] == "individuelle"]
    for (zone, produit), g in ind.groupby(["zone_id", "produit_id"], sort=True):
        unites.append({
            "id": f"IND-{zone}-{produit}", "type": "individuelle", "produit": produit, "zone": zone,
            "D": float(g["quantite_kg"].sum()), "g": 1, "commandes": list(g.itertuples()),
        })
    return unites


# --------------------------------------------------------------------------- #
# 3. Prétraitement : hubs retenus et sources éligibles E(k)
# --------------------------------------------------------------------------- #
def _quantite_source(src: tuple, D: SimpleNamespace) -> float:
    if src[0] == "P":
        return D.offre[(src[1], src[2])]
    return D.stock[(src[1], src[2], src[3])]


def _sources_du_hub(h: str, u: dict, hz: str, D: SimpleNamespace) -> list[tuple]:
    """Sources éligibles du hub h pour l'unité u (conditions 1 à 5 de la fiche)."""
    p = u["produit"]
    cat = D.produit[p]["categorie"]
    if not D.accepte.get(h, {}).get(cat, False):          # condition 3 (hub de la source)
        return []
    if h != hz and (h, hz) not in D.c_nav:                # pas de navette : pas de coût, pas de source
        return []
    res = []
    for i in D.prod_par_hub.get((h, p), []):
        if D.grade.get((i, p), 0) < u["g"]:               # condition 2 : grade
            continue
        if cat in ("frais", "seche"):                     # condition 4 : quota positif
            if D.quota.get((D.zone_cueillette.get(i), p), 0.0) <= EPS:
                continue
        if cat == "frais" and h != hz and D.c_nav[(h, hz)][1] != 1:   # condition 5 : fraîcheur
            continue
        res.append(("P", i, p))
    if u["g"] == 1 and D.produit[p]["stockable"] == 1:    # le stock n'est pas suivi par grade
        for a in D.stock_par_hub.get((h, p), []):
            res.append(("S", h, p, a))
    return res


def selectionner_sources(u: dict, D: SimpleNamespace) -> tuple[list[tuple], list[str]]:
    """Condition 6 : hub de la zone d'abord, puis hubs voisins tant que l'offre est jugée insuffisante."""
    hz = D.hub_zone[u["zone"]]
    cat = D.produit[u["produit"]]["categorie"]
    if not D.accepte.get(hz, {}).get(cat, False):         # condition 3 (hub de la zone)
        return [], [hz]

    s_max = D.param["s_max"]
    rho = D.param["rho_marge_offre"]
    n_max = int(D.param["n_max_hubs_demande"])
    nb_min_prod = math.ceil(1.0 / s_max - 1e-9)

    voisins = sorted(
        (h for h in D.hubs if h != hz and (h, hz) in D.c_nav),
        key=lambda h: D.c_nav[(h, hz)][0],                # coût de navette croissant
    )
    candidats = [hz] + voisins

    sources, retenus = [], []
    for h in candidats[:n_max]:
        sources += _sources_du_hub(h, u, hz, D)
        retenus.append(h)
        offre_eligible = sum(_quantite_source(s, D) for s in sources)
        nb_prod = sum(1 for s in sources if s[0] == "P")
        insuffisant = offre_eligible < rho * u["D"] - EPS
        trop_peu = u["type"] == "groupee" and nb_prod < nb_min_prod
        if not (insuffisant or trop_peu):
            break
    return sources, retenus


# --------------------------------------------------------------------------- #
# 4. Coût estimé c_{s,k}
# --------------------------------------------------------------------------- #
def _hub_source(src: tuple, D: SimpleNamespace) -> str:
    return D.hub_prod[src[1]] if src[0] == "P" else src[1]


def cout_source(src: tuple, u: dict, D: SimpleNamespace) -> tuple[float, float]:
    """Retourne (coût du modèle, bonus de péremption inclus dans ce coût)."""
    mu = D.param["cout_manutention_hub_dt_kg"]
    b = D.param["bonus_peremption_dt_kg"]
    hz = D.hub_zone[u["zone"]]
    cle_liv = (hz, u["zone"])
    if cle_liv not in D.c_liv:
        raise KeyError(f"M2 : couts_livraison.csv sans ligne pour (hub, zone) = {cle_liv}")
    h = _hub_source(src, D)
    c = D.c_liv[cle_liv]
    if h != hz:
        c += D.c_nav[(h, hz)][0] + mu
    if src[0] == "P":
        i = src[1]
        if i not in D.c_col:
            raise KeyError(f"M2 : couts_collecte.csv sans ligne pour la productrice {i}")
        return D.c_col[i] + mu + c, 0.0
    a, p = src[3], src[2]
    bonus = b if a >= D.produit[p]["duree_vie"] - 1 else 0.0
    return c - bonus, bonus


# --------------------------------------------------------------------------- #
# 5. Modèle Gurobi
# --------------------------------------------------------------------------- #
def resoudre(unites: list[dict], E: dict, D: SimpleNamespace, offre_atteignable: bool = False,
             verbose: bool = False) -> SimpleNamespace:
    s_max = D.param["s_max"]
    alpha_max = D.param["alpha_max"]
    lam = D.param["lambda_equite_dt"]
    pi = D.param["penalite_non_servi_dt_kg"]

    m = gp.Model("M2")
    m.Params.OutputFlag = 1 if verbose else 0

    q, u_var, cout, bonus = {}, {}, {}, {}
    par_source = defaultdict(list)       # source -> [(k, variable)]
    plafond = defaultdict(float)         # source -> somme des quantités atteignables (option)

    for u in unites:
        k = u["id"]
        if not E[k]:
            continue
        u_var[k] = m.addVar(lb=0.0, obj=pi, name=f"u[{k}]")
        for s in E[k]:
            c, b = cout_source(s, u, D)
            cout[s, k], bonus[s, k] = c, b
            ub = s_max * u["D"] if (u["type"] == "groupee" and s[0] == "P") else GRB.INFINITY
            q[s, k] = m.addVar(lb=0.0, ub=ub, obj=c, name=f"q[{'|'.join(map(str, s))},{k}]")
            par_source[s].append((k, q[s, k]))
            plafond[s] += s_max * u["D"] if u["type"] == "groupee" else u["D"]

    # Demande : chaque unité est servie ou comptée non servie
    for u in unites:
        k = u["id"]
        if k in u_var:
            m.addConstr(gp.quicksum(q[s, k] for s in E[k]) + u_var[k] == u["D"], name=f"demande[{k}]")

    # Offre des productrices et stock des hubs
    c_offre, c_stock = {}, {}
    for s, lst in par_source.items():
        somme = gp.quicksum(v for _, v in lst)
        if s[0] == "P":
            c_offre[s] = m.addConstr(somme <= D.offre[(s[1], s[2])], name=f"offre[{s[1]},{s[2]}]")
        else:
            c_stock[s] = m.addConstr(somme <= D.stock[(s[1], s[2], s[3])], name=f"stock[{s[1]},{s[2]},{s[3]}]")

    # Quota de cueillette (produits frais ou secs) : somme par (zone de cueillette, produit)
    par_quota = defaultdict(list)
    for s, lst in par_source.items():
        if s[0] == "P" and D.produit[s[2]]["categorie"] in ("frais", "seche"):
            par_quota[(D.zone_cueillette[s[1]], s[2])] += [v for _, v in lst]
    c_quota = {
        cle: m.addConstr(gp.quicksum(vs) <= D.quota.get(cle, 0.0), name=f"quota[{cle[0]},{cle[1]}]")
        for cle, vs in par_quota.items()
    }

    # Équité : chaque productrice éligible vend au moins la part alpha_p de son offre
    produits_eq = sorted({s[2] for s in par_source if s[0] == "P"})
    alpha = {p: m.addVar(lb=0.0, ub=alpha_max, obj=-lam, name=f"alpha[{p}]") for p in produits_eq}
    for s, lst in par_source.items():
        if s[0] != "P":
            continue
        o = D.offre[(s[1], s[2])]
        if offre_atteignable:                      # variante : offre atteignable Ô = min(O, demande accessible)
            o = min(o, plafond[s])
        m.addConstr(alpha[s[2]] * o <= gp.quicksum(v for _, v in lst), name=f"equite[{s[1]},{s[2]}]")

    m.ModelSense = GRB.MINIMIZE
    m.optimize()
    if m.Status != GRB.OPTIMAL:
        raise RuntimeError(f"M2 : le solveur n'a pas trouvé d'optimum (statut Gurobi {m.Status}). "
                           "Le modèle est censé être toujours faisable (alpha = 0, u >= 0).")

    R = SimpleNamespace(
        objectif=m.ObjVal,
        x={key: v.X for key, v in q.items()},
        u={k: v.X for k, v in u_var.items()},
        alpha={p: v.X for p, v in alpha.items()},
        cout=cout, bonus=bonus,
        pi_offre={s: -c.Pi for s, c in c_offre.items()},      # gain d'un kg d'offre en plus (DT/kg)
        pi_quota={cle: -c.Pi for cle, c in c_quota.items()},  # gain d'un kg de quota en plus (DT/kg)
    )
    return R


# --------------------------------------------------------------------------- #
# 6. Post-traitement : retour aux commandes individuelles
# --------------------------------------------------------------------------- #
def _ligne_affectation(semaine, commande_id, src, qte, D):
    return {
        "semaine": semaine,
        "commande_id": commande_id,
        "source_type": "productrice" if src[0] == "P" else "stock",
        "source_id": src[1],
        "hub_source_id": _hub_source(src, D),
        "produit_id": src[2],
        "classe_age": src[3] if src[0] == "S" else None,
        "quantite_kg": round(qte, 6),
    }


def repartir_individuelles(u: dict, E_k: list, R: SimpleNamespace, D: SimpleNamespace):
    """Distribue les kg d'une unité (zone, produit) entre ses commandes individuelles.

    Règles de la fiche : commandes triées par date limite croissante ; sources triées
    (hub de la zone d'abord, puis coût croissant) ; chaque commande prend une seule source
    si possible, sinon elle est découpée ; en cas de manque, les dernières commandes
    (dates limites les plus lointaines) sont les non servies.
    """
    hz = D.hub_zone[u["zone"]]
    cmds = sorted(u["commandes"], key=lambda r: (r.jour_commande + r.delai_max_jours, r.commande_id))
    reste = {s: R.x[s, u["id"]] for s in E_k if R.x[s, u["id"]] > EPS}
    ordre = sorted(reste, key=lambda s: (_hub_source(s, D) != hz, R.cout[s, u["id"]]))

    besoin = {r.commande_id: float(r.quantite_kg) for r in cmds}
    non_servi = defaultdict(float)
    manque = R.u.get(u["id"], 0.0)
    for r in reversed(cmds):
        if manque <= EPS:
            break
        part = min(besoin[r.commande_id], manque)
        besoin[r.commande_id] -= part
        non_servi[r.commande_id] += part
        manque -= part

    lignes = []
    for r in cmds:
        cid, need = r.commande_id, besoin[r.commande_id]
        if need <= EPS:
            continue
        unique = next((s for s in ordre if reste[s] >= need - EPS), None)
        if unique is not None:
            prise = min(need, reste[unique])
            reste[unique] -= prise
            lignes.append((cid, unique, prise))
            continue
        for s in ordre:                                    # découpage sur plusieurs sources
            if need <= EPS:
                break
            prise = min(need, reste[s])
            if prise > EPS:
                reste[s] -= prise
                need -= prise
                lignes.append((cid, s, prise))
    return lignes, dict(non_servi)


# --------------------------------------------------------------------------- #
# 7. Écriture des sorties
# --------------------------------------------------------------------------- #
def _ecrire_semaine(chemin: Path, df: pd.DataFrame, semaine: int, colonnes: list[str]) -> None:
    """Fichier cumulatif : on supprime d'abord les lignes de la semaine, puis on ajoute les nouvelles."""
    df = df.reindex(columns=colonnes)
    if "classe_age" in df.columns:
        df["classe_age"] = df["classe_age"].astype("Int64")
    if chemin.exists():
        ancien = pd.read_csv(chemin)
        ancien = ancien[ancien["semaine"] != semaine]
        if "classe_age" in ancien.columns:
            ancien["classe_age"] = ancien["classe_age"].astype("Int64")
        if len(ancien):
            df = ancien if df.empty else pd.concat([ancien, df], ignore_index=True)
    df.to_csv(chemin, index=False)


UNITES_KPI = {
    "cout_estime_total": "DT", "kg_servis": "kg", "kg_non_servis": "kg", "taux_service": "0-1",
    "alpha": "0-1", "nb_productrices_vendeuses": "", "part_vente_stock": "0-1",
    "kg_stock_peremption_vendu": "kg", "prix_ombre_offre": "DT/kg", "prix_ombre_quota": "DT/kg",
}


# --------------------------------------------------------------------------- #
# 8. Orchestration
# --------------------------------------------------------------------------- #
def run_M2(semaine: int, data_dir: str | Path = "data", params_override: dict | None = None,
           ecrire: bool = True, offre_atteignable: bool = False, verbose: bool = False) -> dict:
    """Exécute M2 pour une semaine.

    params_override   remplace des paramètres de parametres.csv (scénarios, balayage de lambda)
    ecrire            False : calcule sans toucher aux fichiers de data/
    offre_atteignable variante optionnelle de l'équité (False = fiche telle quelle)
    """
    D = charger(semaine, data_dir, params_override)
    unites = construire_unites(D)

    E, hubs_retenus, non_servis, affectations = {}, {}, [], []
    for u in unites:
        E[u["id"]], hubs_retenus[u["id"]] = selectionner_sources(u, D)
        if not E[u["id"]]:
            for r in u["commandes"]:
                non_servis.append({"semaine": semaine, "commande_id": r.commande_id,
                                   "kg_non_servis": float(r.quantite_kg), "raison": "aucune_source_eligible"})

    unites_modele = [u for u in unites if E[u["id"]]]
    R = resoudre(unites_modele, E, D, offre_atteignable, verbose) if unites_modele else SimpleNamespace(
        objectif=0.0, x={}, u={}, alpha={}, cout={}, bonus={}, pi_offre={}, pi_quota={})

    # Affectations et non servis par commande
    for u in unites_modele:
        k = u["id"]
        if u["type"] == "groupee":
            cid = u["commandes"][0].commande_id
            for s in E[k]:
                if R.x[s, k] > EPS:
                    affectations.append(_ligne_affectation(semaine, cid, s, R.x[s, k], D))
            if R.u[k] > EPS:
                non_servis.append({"semaine": semaine, "commande_id": cid,
                                   "kg_non_servis": round(R.u[k], 6), "raison": "offre_insuffisante"})
        else:
            lignes, ns = repartir_individuelles(u, E[k], R, D)
            for cid, s, qte in lignes:
                affectations.append(_ligne_affectation(semaine, cid, s, qte, D))
            for cid, kg in ns.items():
                non_servis.append({"semaine": semaine, "commande_id": cid,
                                   "kg_non_servis": round(kg, 6), "raison": "offre_insuffisante"})

    # Offre et quota restants
    pris_offre, pris_quota = defaultdict(float), defaultdict(float)
    kg_stock, kg_stock_perem, vendeuses = 0.0, 0.0, defaultdict(set)
    cout_total = 0.0
    for (s, k), val in R.x.items():
        if val <= EPS:
            continue
        cout_total += (R.cout[s, k] + R.bonus[s, k]) * val      # coût estimé sans le bonus de péremption
        if s[0] == "P":
            pris_offre[(s[1], s[2])] += val
            vendeuses[s[2]].add(s[1])
            if D.produit[s[2]]["categorie"] in ("frais", "seche"):
                pris_quota[(D.zone_cueillette[s[1]], s[2])] += val
        else:
            kg_stock += val
            if s[3] >= D.produit[s[2]]["duree_vie"] - 1:
                kg_stock_perem += val

    offre_restante = pd.DataFrame([
        {"semaine": semaine, "productrice_id": r.productrice_id, "produit_id": r.produit_id,
         "kg_restant": round(float(r.kg_declares) - pris_offre[(r.productrice_id, r.produit_id)], 6)}
        for r in D.offres_lignes.itertuples()
    ])
    quota_restant = pd.DataFrame([
        {"semaine": semaine, "zone_cueillette_id": r.zone_cueillette_id, "produit_id": r.produit_id,
         "quota_restant_kg": round(float(r.quota_kg) - pris_quota[(r.zone_cueillette_id, r.produit_id)], 6)}
        for r in D.quotas_lignes.itertuples()
    ])

    # Indicateurs
    demande_totale = float(sum(u["D"] for u in unites))
    kg_non_servis = float(sum(n["kg_non_servis"] for n in non_servis))
    kg_servis = demande_totale - kg_non_servis
    kpi = [
        ("cout_estime_total", "", cout_total),
        ("kg_servis", "", kg_servis),
        ("kg_non_servis", "", kg_non_servis),
        ("taux_service", "", kg_servis / demande_totale if demande_totale > 0 else 1.0),
        ("part_vente_stock", "", kg_stock / kg_servis if kg_servis > 0 else 0.0),
        ("kg_stock_peremption_vendu", "", kg_stock_perem),
    ]
    kpi += [("alpha", p, a) for p, a in sorted(R.alpha.items())]
    kpi += [("nb_productrices_vendeuses", p, len(v)) for p, v in sorted(vendeuses.items())]
    kpi += [("prix_ombre_offre", f"{s[1]}-{s[2]}", v) for s, v in sorted(R.pi_offre.items()) if abs(v) > 1e-9]
    kpi += [("prix_ombre_quota", f"{f}-{p}", v) for (f, p), v in sorted(R.pi_quota.items()) if abs(v) > 1e-9]
    kpi_df = pd.DataFrame([
        {"semaine": semaine, "indicateur": ind, "element_id": el, "valeur": round(float(val), 6),
         "unite": UNITES_KPI[ind]} for ind, el, val in kpi
    ])

    resultat = {
        "affectations": pd.DataFrame(affectations, columns=COLONNES_AFFECTATIONS),
        "offre_restante": offre_restante,
        "quota_restant": quota_restant,
        "non_servis": pd.DataFrame(non_servis, columns=COLONNES_NON_SERVIS),
        "kpi": kpi_df,
        "hubs_retenus": hubs_retenus,
        "objectif": R.objectif,
    }

    if ecrire:
        d = Path(data_dir)
        _ecrire_semaine(d / "affectations_M2.csv", resultat["affectations"], semaine, COLONNES_AFFECTATIONS)
        _ecrire_semaine(d / "offre_restante.csv", offre_restante, semaine, COLONNES_OFFRE_RESTANTE)
        _ecrire_semaine(d / "quota_restant.csv", quota_restant, semaine, COLONNES_QUOTA_RESTANT)
        _ecrire_semaine(d / "non_servis_M2.csv", resultat["non_servis"], semaine, COLONNES_NON_SERVIS)
        _ecrire_semaine(d / "kpi_M2.csv", kpi_df, semaine, COLONNES_KPI)
    return resultat


if __name__ == "__main__":
    import argparse

    ap = argparse.ArgumentParser(description="Exécute le module M2 pour une semaine.")
    ap.add_argument("semaine", type=int)
    ap.add_argument("--data", default="data")
    ap.add_argument("--verbose", action="store_true")
    a = ap.parse_args()
    res = run_M2(a.semaine, a.data, verbose=a.verbose)
    print(res["kpi"].to_string(index=False))