"""
M3 · Stock tampon (dépôt-vente) : modèle PLM à horizon glissant.

Chaque semaine t, après M2, M3 décide quelle partie de l'offre non vendue est
déposée dans les hubs (dépôt-vente) pour être vendue plus tard. Le modèle est
planifié sur H semaines (`horizon_M3_semaines`) mais seules les décisions de la
semaine t sont appliquées.

Contrat de données : voir "Catalogue des fichiers" et "M3 - Stock tampon".

Entrées (dossier data/) :
    offre_restante.csv, quota_restant.csv, affectations_M2.csv  (M2, semaine t)
    stock_hubs.csv (semaine t), offres.csv, demande_base.csv,
    demande_attendue.csv (semaine t), commandes_groupees.csv, produits.csv,
    points.csv, hubs.csv, affectation_productrices.csv, affectation_zones.csv,
    couts_collecte.csv (semaine t), parametres.csv

Sorties (dossier data/) :
    transferts_M3.csv            (semaine t)
    stock_hubs.csv               (lignes semaine t + 1)
    stock_peremption.csv         (lignes semaine t + 1)
    kpi_M3.csv                   (semaine t)

Utilisation :
    from m3_stock_tampon import run_M3
    run_M3(semaine=1)                      # lit et écrit dans data/
    python m3_stock_tampon.py 1 --data data
"""
from __future__ import annotations

import argparse
import logging
from collections import defaultdict
from pathlib import Path
from types import SimpleNamespace

import gurobipy as gp
import pandas as pd
from gurobipy import GRB

DATA_DIR = Path("data")
EPS = 1e-6  # seuil en dessous duquel une quantité est considérée comme nulle

logger = logging.getLogger("M3")

PARAMS_REQUIS = [
    "horizon_M3_semaines",
    "penalite_rupture_dt_kg",
    "penalite_stock_securite_dt_kg",
    "n_max_transferts_semaine",
]

COLS_TRANSFERTS = ["semaine", "productrice_id", "hub_id", "produit_id", "quantite_kg"]
COLS_STOCK = ["semaine", "hub_id", "produit_id", "classe_age", "kg"]
COLS_PEREMPTION = ["semaine", "hub_id", "produit_id", "kg"]
COLS_KPI = ["semaine", "indicateur", "element_id", "valeur", "unite"]


# ----------------------------------------------------------------------------
# Lecture / écriture
# ----------------------------------------------------------------------------
def _read(name: str, data_dir: Path, required: bool = True) -> pd.DataFrame:
    path = data_dir / name
    if not path.exists():
        if required:
            raise FileNotFoundError(f"M3 : fichier d'entrée manquant : {path}")
        return pd.DataFrame()
    return pd.read_csv(path)


def _week(df: pd.DataFrame, semaine: int) -> pd.DataFrame:
    if df.empty or "semaine" not in df.columns:
        return df.iloc[0:0]
    return df[df["semaine"] == semaine]


def _write_weekly(path: Path, rows: list, semaine: int, columns: list) -> None:
    """Fichier hebdomadaire cumulatif : supprime les lignes de `semaine`,
    ajoute les nouvelles, ne touche jamais aux autres semaines."""
    new = pd.DataFrame(rows, columns=columns)
    if path.exists():
        old = pd.read_csv(path)
        if "semaine" in old.columns:
            old = old[old["semaine"] != semaine]
        out = old if new.empty else pd.concat([old, new], ignore_index=True)
    else:
        out = new
    out[columns].to_csv(path, index=False)


def _load_params(data_dir: Path) -> dict:
    df = _read("parametres.csv", data_dir)
    params = dict(zip(df["cle"], df["valeur"]))
    manquants = [k for k in PARAMS_REQUIS if k not in params]
    if manquants:
        raise KeyError(f"M3 : paramètres absents de parametres.csv : {manquants}")
    return params


# ----------------------------------------------------------------------------
# Chargement et prétraitement des entrées
# ----------------------------------------------------------------------------
def _load_inputs(t: int, data_dir: Path) -> SimpleNamespace:
    warnings: list[str] = []
    P = _load_params(data_dir)
    H = int(P["horizon_M3_semaines"])
    if H < 1:
        raise ValueError("M3 : horizon_M3_semaines doit être >= 1")

    # --- produits stockables ---------------------------------------------------
    prod: dict[str, dict] = {}
    for r in _read("produits.csv", data_dir).itertuples(index=False):
        if int(r.stockable) != 1:
            continue
        prod[r.produit_id] = dict(
            cat=r.categorie,
            L=max(1, int(r.duree_vie_semaines)),
            theta=float(r.taux_perte_reception),
            k=float(r.cout_stockage_dt_kg_semaine),
            v=float(r.valeur_perte_dt_kg),
            ss=float(r.stock_securite_kg) if pd.notna(r.stock_securite_kg) else 0.0,
            e=float(r.coef_volume) if pd.notna(r.coef_volume) else 1.0,
        )

    # --- hubs ouverts ------------------------------------------------------------
    hub: dict[str, dict] = {}
    for r in _read("hubs.csv", data_dir).itertuples(index=False):
        hub[r.hub_id] = dict(
            C=float(r.capacite_stockage_kg),
            F=float(r.cout_fixe_transfert_dt),
            acc={
                "frais": int(r.accepte_frais),
                "seche": int(r.accepte_seche),
                "fini": int(r.accepte_fini),
            },
        )

    def accepte(h: str, p: str) -> bool:
        return hub[h]["acc"][prod[p]["cat"]] == 1

    HP = [(h, p) for h in hub for p in prod if accepte(h, p)]

    # --- rattachements M1 ----------------------------------------------------------
    ap = _read("affectation_productrices.csv", data_dir)
    aff_prod = dict(zip(ap["productrice_id"], ap["hub_id"]))
    az = _read("affectation_zones.csv", data_dir)
    aff_zone = dict(zip(az["zone_id"], az["hub_id"]))
    omega: dict[str, list] = defaultdict(list)
    for i, h in aff_prod.items():
        omega[h].append(i)

    pts = _read("points.csv", data_dir)
    f_of = {
        r.point_id: r.zone_cueillette_id
        for r in pts.itertuples(index=False)
        if r.type_point == "productrice"
    }
    zone_of = {
        r.point_id: r.zone_id
        for r in pts.itertuples(index=False)
        if r.type_point == "client"
    }

    # --- semaine t : données exactes ------------------------------------------------
    offre_rest = _week(_read("offre_restante.csv", data_dir), t)
    R = {
        (r.productrice_id, r.produit_id): max(0.0, float(r.kg_restant))
        for r in offre_rest.itertuples(index=False)
    }
    quota_rest = _week(_read("quota_restant.csv", data_dir), t)
    Q = {
        (r.zone_cueillette_id, r.produit_id): max(0.0, float(r.quota_restant_kg))
        for r in quota_rest.itertuples(index=False)
    }
    cc = _week(_read("couts_collecte.csv", data_dir), t)
    c_col = dict(zip(cc["productrice_id"], cc["cout_dt_kg"].astype(float)))

    # Candidats au dépôt (i, p) avec leur borne : offre restante et quota restant
    cand: dict[tuple, float] = {}
    for (i, p), r_ip in R.items():
        if p not in prod or i not in aff_prod:
            continue
        h = aff_prod[i]
        if h not in hub or not accepte(h, p):
            continue
        ub = r_ip
        if prod[p]["cat"] in ("frais", "seche"):  # produits sous quota : absent = 0
            ub = min(ub, Q.get((f_of.get(i), p), 0.0))
        if ub > EPS:
            if i not in c_col:
                raise ValueError(f"M3 : coût de collecte absent pour {i} (semaine {t})")
            cand[(i, p)] = ub

    # Stock de départ après les ventes de M2 : S' = S - V_M2 (jamais négatif)
    S: dict[tuple, float] = defaultdict(float)
    for r in _week(_read("stock_hubs.csv", data_dir), t).itertuples(index=False):
        if r.produit_id in prod and r.hub_id in hub:
            S[(r.hub_id, r.produit_id, int(r.classe_age))] += float(r.kg)
    V_m2: dict[tuple, float] = defaultdict(float)
    aff = _week(_read("affectations_M2.csv", data_dir), t)
    if not aff.empty:
        aff = aff[aff["source_type"] == "stock"]
    for r in aff.itertuples(index=False):
        V_m2[(r.source_id, r.produit_id, int(r.classe_age))] += float(r.quantite_kg)
    Sp: dict[tuple, float] = {}
    for key in set(S) | set(V_m2):
        h, p, a = key
        if p not in prod or h not in hub:
            continue
        val = S.get(key, 0.0) - V_m2.get(key, 0.0)
        if val < -EPS:
            warnings.append(
                f"stock négatif après M2 pour {key} : {val:.3f} kg (erreur de données, mis à 0)"
            )
            val = 0.0
        if a < 1 or a > prod[p]["L"]:
            if val > EPS:
                warnings.append(f"classe d'âge hors bornes ignorée : {key}")
            continue
        if val > EPS:
            Sp[key] = val

    # --- horizon : tronqué si les données s'arrêtent avant -------------------------------
    offres = _read("offres.csv", data_dir)
    offres = offres[offres["produit_id"].isin(prod)]
    dbase = _read("demande_base.csv", data_dir)
    dbase = dbase[dbase["produit_id"].isin(prod)]
    derniere = int(min(offres["semaine"].max(), dbase["semaine"].max()))
    tmax = max(t, min(t + H - 1, derniere))
    if tmax < t + H - 1:
        warnings.append(
            f"horizon tronqué à {tmax - t + 1} semaine(s) (données jusqu'à la semaine {derniere})"
        )

    # --- semaines futures : prévisions agrégées par hub --------------------------------------
    # Facteur prix phi(z, p) = demande_attendue(t) / demande_base(t)
    att_t = _week(_read("demande_attendue.csv", data_dir), t)
    att = {(r.zone_id, r.produit_id): float(r.kg) for r in att_t.itertuples(index=False)}
    base_t = _week(dbase, t)
    base_t_d = {(r.zone_id, r.produit_id): float(r.kg) for r in base_t.itertuples(index=False)}

    def phi(z: str, p: str) -> float:
        b = base_t_d.get((z, p), 0.0)
        return att.get((z, p), b) / b if b > EPS else 1.0

    Dhat: dict[tuple, float] = defaultdict(float)
    fut = dbase[(dbase["semaine"] > t) & (dbase["semaine"] <= tmax)]
    for r in fut.itertuples(index=False):
        h = aff_zone.get(r.zone_id)
        if h in hub:
            Dhat[(h, r.produit_id, int(r.semaine))] += float(r.kg) * phi(r.zone_id, r.produit_id)
    grp = _read("commandes_groupees.csv", data_dir, required=False)
    if not grp.empty:
        grp = grp[(grp["semaine"] > t) & (grp["semaine"] <= tmax) & grp["produit_id"].isin(prod)]
        for r in grp.itertuples(index=False):
            h = aff_zone.get(zone_of.get(r.client_id))
            if h in hub:
                Dhat[(h, r.produit_id, int(r.semaine))] += float(r.quantite_kg)

    Ohat: dict[tuple, float] = defaultdict(float)
    for r in offres[(offres["semaine"] > t) & (offres["semaine"] <= tmax)].itertuples(index=False):
        h = aff_prod.get(r.productrice_id)
        if h in hub:
            Ohat[(h, r.produit_id, int(r.semaine))] += float(r.kg_declares)

    Fweeks = list(range(t + 1, tmax + 1))
    Oplus: dict[tuple, float] = {}
    N: dict[tuple, float] = {}
    for (h, p) in HP:
        for tau in Fweeks:
            d, o = Dhat.get((h, p, tau), 0.0), Ohat.get((h, p, tau), 0.0)
            Oplus[(h, p, tau)] = max(0.0, o - d)
            N[(h, p, tau)] = max(0.0, d - o)

    # Coût moyen de collecte par hub, pondéré par l'offre de la semaine t
    cbar: dict[str, float] = {}
    off_t = _week(offres, t)
    poids_i: dict[str, float] = defaultdict(float)
    for r in off_t.itertuples(index=False):
        poids_i[r.productrice_id] += float(r.kg_declares)
    for h in hub:
        membres = [i for i in omega.get(h, []) if i in c_col]
        if not membres:
            cbar[h] = 0.0
            continue
        w = sum(poids_i.get(i, 0.0) for i in membres)
        if w > EPS:
            cbar[h] = sum(poids_i.get(i, 0.0) * c_col[i] for i in membres) / w
        else:
            cbar[h] = sum(c_col[i] for i in membres) / len(membres)

    return SimpleNamespace(
        t=t, tmax=tmax, P=P, prod=prod, hub=hub, HP=HP, aff_prod=aff_prod, omega=omega,
        f_of=f_of, c_col=c_col, cand=cand, Q=Q, Sp=Sp, Oplus=Oplus, N=N, cbar=cbar,
        Fweeks=Fweeks, warnings=warnings,
    )


# ----------------------------------------------------------------------------
# Modèle PLM
# ----------------------------------------------------------------------------
def _solve(inp: SimpleNamespace) -> SimpleNamespace:
    t, tmax, P = inp.t, inp.tmax, inp.P
    prod, hub, HP = inp.prod, inp.hub, inp.HP
    Tw = list(range(t, tmax + 1))                     # semaines décidées dans l'horizon
    Fweeks = inp.Fweeks                               # semaines futures (> t)
    Iweeks = list(range(t + 1, max(t + 1, tmax) + 1)) # stock de début de semaine (t + 1 toujours)

    pi_R = float(P["penalite_rupture_dt_kg"])
    pi_SS = float(P["penalite_stock_securite_dt_kg"])
    n_max = int(P["n_max_transferts_semaine"])
    # Pénalité de dépassement de capacité (variable de secours, garde le modèle
    # toujours réalisable si R3 a fait déborder le stock) : dérivée des données.
    pen_ov = 10.0 * max([pi_R, pi_SS] + [d["v"] for d in prod.values()])

    m = gp.Model("M3")
    m.Params.OutputFlag = 0
    if "time_limit_s" in P:
        m.Params.TimeLimit = float(P["time_limit_s"])
    if "mip_gap" in P:
        m.Params.MIPGap = float(P["mip_gap"])

    obj = gp.LinExpr()

    # --- dépôts de la semaine t (appliqués) --------------------------------------------------
    X = {}
    for (i, p), ub in inp.cand.items():
        X[i, p] = m.addVar(lb=0.0, ub=ub, name=f"X[{i},{p}]")
        obj += (inp.c_col[i] + prod[p]["v"] * prod[p]["theta"]) * X[i, p]

    # quota restant (une contrainte par zone de cueillette et produit sous quota)
    par_zone: dict[tuple, list] = defaultdict(list)
    for (i, p) in X:
        if prod[p]["cat"] in ("frais", "seche"):
            par_zone[(inp.f_of.get(i), p)].append(X[i, p])
    for (f, p), vs in par_zone.items():
        m.addConstr(gp.quicksum(vs) <= inp.Q.get((f, p), 0.0), name=f"quota[{f},{p}]")

    Xhp_t = {
        (h, p): gp.quicksum(X[i, p] for i in inp.omega.get(h, []) if (i, p) in X)
        for (h, p) in HP
    }

    # --- dépôts planifiés des semaines futures (agrégés par hub) ----------------------------
    Xf = {}
    for (h, p) in HP:
        for tau in Fweeks:
            ub = inp.Oplus[(h, p, tau)]
            if ub > EPS:
                Xf[h, p, tau] = m.addVar(lb=0.0, ub=ub, name=f"Xf[{h},{p},{tau}]")
                obj += (inp.cbar[h] + prod[p]["v"] * prod[p]["theta"]) * Xf[h, p, tau]

    def dep(h, p, tau):
        """kg déposés au hub h en semaine tau (expression ou 0)."""
        if tau == t:
            return Xhp_t[(h, p)]
        return Xf.get((h, p, tau), 0.0)

    # --- coût fixe de transfert et nombre de transferts ---------------------------------------
    y = {}
    for h in hub:
        for tau in Tw:
            if tau == t:
                big = sum(ub for (i, p), ub in inp.cand.items() if inp.aff_prod[i] == h)
            else:
                big = sum(inp.Oplus[(h, p, tau)] for (hh, p) in HP if hh == h)
            if big <= EPS:
                continue
            y[h, tau] = m.addVar(vtype=GRB.BINARY, name=f"y[{h},{tau}]")
            obj += hub[h]["F"] * y[h, tau]
            m.addConstr(
                gp.quicksum(dep(h, p, tau) for (hh, p) in HP if hh == h) <= big * y[h, tau],
                name=f"fixe[{h},{tau}]",
            )
    for tau in Tw:
        vs = [y[h, tau] for h in hub if (h, tau) in y]
        if vs:
            m.addConstr(gp.quicksum(vs) <= n_max, name=f"nmax[{tau}]")

    # --- stock, ventes, pertes --------------------------------------------------------------
    I, V, G, r, sig = {}, {}, {}, {}, {}
    for (h, p) in HP:
        L, k, v = prod[p]["L"], prod[p]["k"], prod[p]["v"]
        for tau in Iweeks:
            for a in range(1, L + 1):
                I[h, p, a, tau] = m.addVar(lb=0.0, name=f"I[{h},{p},{a},{tau}]")
                obj += k * I[h, p, a, tau]
        for tau in Fweeks:
            for a in range(1, L + 1):
                V[h, p, a, tau] = m.addVar(lb=0.0, name=f"V[{h},{p},{a},{tau}]")
            G[h, p, tau] = m.addVar(lb=0.0, name=f"G[{h},{p},{tau}]")
            r[h, p, tau] = m.addVar(lb=0.0, name=f"r[{h},{p},{tau}]")
            sig[h, p, tau] = m.addVar(lb=0.0, name=f"sig[{h},{p},{tau}]")
            obj += v * G[h, p, tau] + pi_R * r[h, p, tau] + pi_SS * sig[h, p, tau]

    # vieillissement : toujours pour tau = t (le stock t + 1 est une sortie, même si H = 1)
    derniere_dyn = max(t, tmax - 1)
    for (h, p) in HP:
        L, theta = prod[p]["L"], prod[p]["theta"]
        for tau in range(t, derniere_dyn + 1):
            m.addConstr(I[h, p, 1, tau + 1] == (1.0 - theta) * dep(h, p, tau),
                        name=f"age1[{h},{p},{tau}]")
            for a in range(1, L):
                if tau == t:   # stock et ventes de la semaine t = données exactes
                    m.addConstr(I[h, p, a + 1, tau + 1] == inp.Sp.get((h, p, a), 0.0),
                                name=f"age[{h},{p},{a},{tau}]")
                else:
                    m.addConstr(I[h, p, a + 1, tau + 1] == I[h, p, a, tau] - V[h, p, a, tau],
                                name=f"age[{h},{p},{a},{tau}]")
        for tau in Fweeks:
            m.addConstr(G[h, p, tau] == I[h, p, L, tau] - V[h, p, L, tau],
                        name=f"perte[{h},{p},{tau}]")
            for a in range(1, L + 1):
                m.addConstr(V[h, p, a, tau] <= I[h, p, a, tau], name=f"vmax[{h},{p},{a},{tau}]")
            m.addConstr(
                gp.quicksum(V[h, p, a, tau] for a in range(1, L + 1)) + r[h, p, tau]
                == inp.N[(h, p, tau)], name=f"vente[{h},{p},{tau}]")
            if prod[p]["ss"] > 0:
                m.addConstr(
                    gp.quicksum(I[h, p, a, tau] for a in range(1, L + 1)) + sig[h, p, tau]
                    >= prod[p]["ss"], name=f"ss[{h},{p},{tau}]")

    # --- capacité de stockage (seul M3 la vérifie) ---------------------------------------------
    ov = {}
    for h in hub:
        for tau in Iweeks:
            ov[h, tau] = m.addVar(lb=0.0, name=f"ov[{h},{tau}]")
            obj += pen_ov * ov[h, tau]
            m.addConstr(
                gp.quicksum(prod[p]["e"] * I[h, p, a, tau]
                            for (hh, p) in HP if hh == h for a in range(1, prod[p]["L"] + 1))
                - ov[h, tau] <= hub[h]["C"], name=f"cap[{h},{tau}]")

    m.setObjective(obj, GRB.MINIMIZE)
    m.optimize()
    if m.SolCount == 0:
        raise RuntimeError(f"M3 : aucune solution (statut Gurobi {m.Status})")

    # --- extraction -------------------------------------------------------------------------------
    val = lambda var: var.X if hasattr(var, "X") else float(var)
    depots = {k: v_.X for k, v_ in X.items() if v_.X > EPS}
    stock_t1 = {
        (h, p, a): I[h, p, a, t + 1].X
        for (h, p) in HP for a in range(1, prod[p]["L"] + 1)
        if I[h, p, a, t + 1].X > EPS
    }
    transferts_h = {h: int(round(y[h, t].X)) if (h, t) in y else 0 for h in hub}
    rupture = defaultdict(float)
    for (h, p, tau), var in r.items():
        rupture[p] += var.X
    depassement = {h: ov[h, t + 1].X for h in hub}

    return SimpleNamespace(
        depots=depots, stock_t1=stock_t1, transferts_h=transferts_h, rupture=dict(rupture),
        depassement=depassement, objectif=m.ObjVal, statut=m.Status,
        gap=m.MIPGap if m.IsMIP else 0.0,
    )


# ----------------------------------------------------------------------------
# Sorties
# ----------------------------------------------------------------------------
def _write_outputs(inp: SimpleNamespace, res: SimpleNamespace, data_dir: Path) -> dict:
    t, prod, hub = inp.t, inp.prod, inp.hub

    # transferts_M3.csv : seulement les décisions de la semaine t
    rows_tr = [
        dict(semaine=t, productrice_id=i, hub_id=inp.aff_prod[i], produit_id=p,
             quantite_kg=round(q, 4))
        for (i, p), q in sorted(res.depots.items())
    ]
    _write_weekly(data_dir / "transferts_M3.csv", rows_tr, t, COLS_TRANSFERTS)

    # stock_hubs.csv et stock_peremption.csv : lignes de la semaine t + 1
    rows_st = [
        dict(semaine=t + 1, hub_id=h, produit_id=p, classe_age=a, kg=round(kg, 4))
        for (h, p, a), kg in sorted(res.stock_t1.items())
    ]
    _write_weekly(data_dir / "stock_hubs.csv", rows_st, t + 1, COLS_STOCK)

    per: dict[tuple, float] = defaultdict(float)
    for (h, p, a), kg in res.stock_t1.items():
        if a >= prod[p]["L"] - 1:
            per[(h, p)] += kg
    rows_pe = [
        dict(semaine=t + 1, hub_id=h, produit_id=p, kg=round(kg, 4))
        for (h, p), kg in sorted(per.items()) if kg > EPS
    ]
    _write_weekly(data_dir / "stock_peremption.csv", rows_pe, t + 1, COLS_PEREMPTION)

    # kpi_M3.csv
    dep_h: dict[str, float] = defaultdict(float)
    rejet_h: dict[str, float] = defaultdict(float)
    for (i, p), q in res.depots.items():
        h = inp.aff_prod[i]
        dep_h[h] += q
        rejet_h[h] += q * prod[p]["theta"]
    perime_h: dict[str, float] = defaultdict(float)  # stock de classe L non vendu en semaine t
    for (h, p, a), kg in inp.Sp.items():
        if a == prod[p]["L"]:
            perime_h[h] += kg
    stock_h: dict[str, float] = defaultdict(float)
    vol_h: dict[str, float] = defaultdict(float)
    cout_stock = 0.0
    for (h, p, a), kg in res.stock_t1.items():
        stock_h[h] += kg
        vol_h[h] += prod[p]["e"] * kg
        cout_stock += prod[p]["k"] * kg

    kpi = []
    def add(ind, elem, valeur, unite):
        kpi.append(dict(semaine=t, indicateur=ind, element_id=elem,
                        valeur=round(float(valeur), 4), unite=unite))
    for h in hub:
        add("kg_deposes", h, dep_h.get(h, 0.0), "kg")
        add("stock_total_kg", h, stock_h.get(h, 0.0), "kg")
        add("taux_occupation", h, vol_h.get(h, 0.0) / hub[h]["C"] if hub[h]["C"] > 0 else 0.0, "0-1")
        add("kg_perdus", h, perime_h.get(h, 0.0) + rejet_h.get(h, 0.0), "kg")
    add("nb_transferts", "", sum(res.transferts_h.values()), "")
    add("cout_stockage_dt", "", cout_stock, "DT")
    for p, kg in sorted(res.rupture.items()):
        add("rupture_prevue_kg", p, kg, "kg")
    add("cout_total_horizon_dt", "", res.objectif, "DT")
    _write_weekly(data_dir / "kpi_M3.csv", kpi, t, COLS_KPI)

    for h, d in res.depassement.items():
        if d > EPS:
            inp.warnings.append(f"capacité de stockage dépassée au hub {h} en semaine {t + 1} : {d:.2f} kg pondérés")
    for w in inp.warnings:
        logger.warning(w)

    return dict(
        semaine=t, horizon_effectif=inp.tmax - t + 1, objectif=res.objectif,
        statut_gurobi=res.statut, mip_gap=res.gap,
        kg_deposes_total=sum(res.depots.values()), nb_depots=len(res.depots),
        nb_transferts=sum(res.transferts_h.values()), avertissements=list(inp.warnings),
    )


# ----------------------------------------------------------------------------
# Point d'entrée
# ----------------------------------------------------------------------------
def run_M3(semaine: int, data_dir: str | Path = DATA_DIR) -> dict:
    """Lit les entrées dans data_dir, résout M3 pour la semaine donnée et écrit
    les sorties dans data_dir. Retourne un résumé (utile à R3 et aux tests)."""
    data_dir = Path(data_dir)
    inp = _load_inputs(int(semaine), data_dir)
    res = _solve(inp)
    return _write_outputs(inp, res, data_dir)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s : %(message)s")
    ap_ = argparse.ArgumentParser(description="M3 · Stock tampon")
    ap_.add_argument("semaine", type=int)
    ap_.add_argument("--data", default=str(DATA_DIR))
    args = ap_.parse_args()
    print(run_M3(args.semaine, args.data))
