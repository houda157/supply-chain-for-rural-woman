"""
M4 · Flux et canaux : PL multiflot par chemins (Gurobi).

Chaque semaine t, après M2 (ventes) et M3 (dépôts), M4 choisit pour chaque flux
le chemin et le moyen de transport (flotte propre, navette, louage, poste,
transporteur), vérifie les capacités (canaux, flotte, traitement des hubs) et
produit la liste des arrêts de la flotte propre avec leurs fenêtres de jours
pour M5.  Spécification : "M4 - Flux et canaux" ; documentation du code :
docs/OVERVIEW_LAYERS_AND_M4.md.

Entrées (dossier data/) :
    affectations_M2.csv, transferts_M3.csv (semaine t), commandes.csv,
    produits.csv, points.csv, hubs.csv,
    affectation_zones.csv, flotte.csv, canaux.csv, matrices.csv,
    couts_collecte.csv, couts_livraison.csv, couts_navette.csv (semaine t),
    parametres.csv, et si présents : couts_corriges.csv, interdits_flotte.csv

Sorties (dossier data/, lignes semaine t seulement) :
    points_M4.csv, troncons_M4.csv, canaux_externes.csv, non_servis_M4.csv,
    prix_ombre.csv, kpi_M4.csv

Utilisation :
    from m4_flux_canaux import run_M4
    run_M4(semaine=1)                       # lit et écrit dans data/
    python m4_flux_canaux.py 1 --data data
"""
from __future__ import annotations

import argparse
import math
from collections import defaultdict
from itertools import combinations_with_replacement
from pathlib import Path
from types import SimpleNamespace

import gurobipy as gp
import pandas as pd
from gurobipy import GRB

DATA_DIR = Path("data")
EPS = 1e-6  # kg en dessous desquels une quantité est considérée nulle

COLS_POINTS = ["semaine", "ligne_id", "point_id", "type_arret", "hub_id", "produit_id",
               "commande_ids", "quantite_kg", "jour_min", "jour_max", "plante_fraiche"]
COLS_TRONCONS = ["semaine", "ligne_id", "type_arret", "commande_id", "source_type",
                 "source_id", "classe_age", "produit_id", "quantite_kg"]
COLS_CANAUX = ["semaine", "commande_id", "canal_id", "hub_id", "quantite_kg", "cout_dt"]
COLS_NON_SERVIS = ["semaine", "commande_id", "source_type", "source_id", "produit_id",
                   "classe_age", "kg_non_servis", "raison"]
COLS_PRIX_OMBRE = ["semaine", "contrainte", "element_id", "valeur_dt_kg"]
COLS_KPI = ["semaine", "indicateur", "element_id", "valeur", "unite"]

REQUIRED_PARAMS = ["jours_ouvres", "delai_hub_jours", "cout_manutention_hub_dt_kg",
                   "penalite_non_servi_dt_kg"]


# --------------------------------------------------------------------------- #
# Lecture / écriture
# --------------------------------------------------------------------------- #
def _read(name: str, data_dir: Path, required: bool = True) -> pd.DataFrame:
    """CSV lu en texte (cellule vide = ''), conversions explicites ensuite."""
    path = data_dir / name
    if not path.exists():
        if required:
            raise FileNotFoundError(f"M4 : fichier d'entrée manquant : {path}")
        return pd.DataFrame()
    return pd.read_csv(path, dtype=str, keep_default_na=False)


def _week(df: pd.DataFrame, t: int) -> pd.DataFrame:
    if df.empty:
        return df
    return df[df["semaine"].astype(float).astype(int) == t]


def _num(x, default=None):
    return default if x in ("", None) else float(x)


def _write_weekly(path: Path, rows: list, t: int, columns: list) -> None:
    """Fichier cumulatif : supprime les lignes semaine t puis ajoute les nouvelles."""
    new = pd.DataFrame(rows, columns=columns)
    if path.exists():
        old = pd.read_csv(path, dtype=str, keep_default_na=False)
        old = old[old["semaine"].astype(float).astype(int) != t]
        new = pd.concat([old[columns], new.astype(str)], ignore_index=True) if len(old) else new
    new.to_csv(path, index=False)


def _days(cell: str, jours_ouvres: int) -> set:
    """`1;3;5` -> {1,3,5}. Cellule vide = pas de restriction (tous les jours)."""
    if cell in ("", None):
        return set(range(1, jours_ouvres + 1))
    return {int(float(d)) for d in cell.split(";") if d != ""}


def _load_inputs(t: int, data_dir: Path) -> SimpleNamespace:
    P = {r.cle: float(r.valeur) for r in _read("parametres.csv", data_dir).itertuples()}
    for k in REQUIRED_PARAMS:
        if k not in P:
            raise ValueError(f"M4 : paramètre manquant dans parametres.csv : {k}")
    J = int(P["jours_ouvres"])

    produits = {r.produit_id: r.categorie for r in _read("produits.csv", data_dir).itertuples()}
    points = {r.point_id: _days(r.jours_disponibles, J)
              for r in _read("points.csv", data_dir).itertuples()}
    hubs = {r.hub_id: float(r.capacite_traitement_kg_semaine)
            for r in _read("hubs.csv", data_dir).itertuples()}
    hub_zone = {r.zone_id: r.hub_id
                for r in _read("affectation_zones.csv", data_dir).itertuples()}

    cmd = {r.commande_id: r for r in _read("commandes.csv", data_dir).itertuples()}

    # flotte : capacité hebdomadaire K^fl (hors location) et présence d'un 4x4
    k_fl = defaultdict(float)
    has_4x4 = defaultdict(bool)
    for r in _read("flotte.csv", data_dir).itertuples():
        if r.disponible != "1" or r.type_vehicule == "location":
            continue
        k_fl[r.hub_id] += J * float(r.capacite_kg)
        has_4x4[r.hub_id] |= r.type_vehicule == "4x4"

    canaux = {}
    for r in _read("canaux.csv", data_dir).itertuples():
        canaux[r.canal_id] = SimpleNamespace(
            fixe=float(r.cout_fixe_dt), km=float(r.cout_dt_kg_km),
            cap=float(r.capacite_kg_semaine), delai=int(float(r.delai_jours)),
            poids_max=_num(r.poids_max_kg), frais_ok=r.frais_autorise == "1",
            vers_client=r.vers_client == "1", entre_hubs=r.entre_hubs == "1")

    mat = {}  # (from, to, type) -> km si accessible
    for r in _read("matrices.csv", data_dir).itertuples():
        mat[(r.from_id, r.to_id, r.type_vehicule)] = float(r.km) if r.accessible == "1" else None

    c_col = {r.productrice_id: float(r.cout_dt_kg)
             for r in _week(_read("couts_collecte.csv", data_dir), t).itertuples()}
    c_liv = {(r.hub_id, r.zone_id): float(r.cout_dt_kg)
             for r in _week(_read("couts_livraison.csv", data_dir), t).itertuples()}
    nav = {(r.hub_origine_id, r.hub_destination_id): (float(r.cout_dt_kg), int(float(r.delai_jours)))
           for r in _week(_read("couts_navette.csv", data_dir), t).itertuples()}

    # boucle M4 <-> M5 : coûts réels qui remplacent les estimations de R2
    for r in _week(_read("couts_corriges.csv", data_dir, required=False), t).itertuples():
        if r.type_cout == "collecte":
            c_col[r.element_id] = float(r.cout_dt_kg)
        elif r.type_cout == "livraison":
            c_liv[(r.hub_id, r.element_id)] = float(r.cout_dt_kg)
    interdits = {(r.commande_id, r.type_arret, r.point_id, r.produit_id)
                 for r in _week(_read("interdits_flotte.csv", data_dir, required=False), t).itertuples()}

    # --- flux (sales M2 + dépôts M3), clés identiques agrégées ---
    flux = {}

    def add(key, **kw):
        if key in flux:
            flux[key].Q += kw["Q"]
        else:
            flux[key] = SimpleNamespace(key=key, **kw)

    for r in _week(_read("affectations_M2.csv", data_dir), t).itertuples():
        q = float(r.quantite_kg)
        if q <= EPS:
            continue
        if r.commande_id not in cmd:
            raise ValueError(f"M4 : commande {r.commande_id} absente de commandes.csv")
        c = cmd[r.commande_id]
        if c.zone_id not in hub_zone:
            raise ValueError(f"M4 : zone {c.zone_id} sans hub dans affectation_zones.csv")
        add((r.commande_id, r.source_type, r.source_id, r.produit_id, r.classe_age),
            Q=q, commande_id=r.commande_id, source_type=r.source_type, source_id=r.source_id,
            classe_age=r.classe_age, produit_id=r.produit_id, hs=r.hub_source_id,
            collecte=r.source_type == "productrice", depot=False, client=c.client_id,
            zone=c.zone_id, hz=hub_zone[c.zone_id], j0=int(float(c.jour_commande)),
            dmax=int(float(c.delai_max_jours)))
    for r in _week(_read("transferts_M3.csv", data_dir), t).itertuples():
        q = float(r.quantite_kg)
        if q <= EPS:
            continue
        cid = f"DEPOT-{r.productrice_id}-{r.produit_id}"
        add((cid, "productrice", r.productrice_id, r.produit_id, ""),
            Q=q, commande_id=cid, source_type="productrice", source_id=r.productrice_id,
            classe_age="", produit_id=r.produit_id, hs=r.hub_id, collecte=True, depot=True,
            client=None, zone=None, hz=None, j0=1, dmax=J - 1)

    return SimpleNamespace(
        t=t, P=P, J=J, mu=P["cout_manutention_hub_dt_kg"], dh=int(P["delai_hub_jours"]),
        pi=P["penalite_non_servi_dt_kg"], produits=produits, points=points, hubs=hubs,
        k_fl=k_fl, has_4x4=has_4x4, canaux=canaux, mat=mat,
        c_col=c_col, c_liv=c_liv, nav=nav, interdits=interdits,
        interdits_fl={(c, p) for c, ty, _, p in interdits if ty in ("livraison", "navette")}, flux=list(flux.values()))


# --------------------------------------------------------------------------- #
# Prétraitement : chemins admissibles, coûts, délais, fenêtres de jours
# --------------------------------------------------------------------------- #
def _fleet_route_ok(inp, hub: str, point: str) -> bool:
    """Route pour la flotte propre de `hub` vers `point` (camionnette, ou 4x4 si le hub en a un)."""
    if inp.mat.get((hub, point, "camionnette")) is not None:
        return True
    return inp.has_4x4[hub] and inp.mat.get((hub, point, "4x4")) is not None


def _canal_cost(inp, e: str, hub: str, dest: str, Q: float):
    """Coût DT/kg d'un envoi externe de Q kg de `hub` à `dest` ; None si pas de route."""
    d = inp.mat.get((hub, dest, "camionnette"))
    if d is None:
        return None
    c = inp.canaux[e]
    n = 1 if c.poids_max is None else math.ceil(Q / c.poids_max - 1e-9)
    return c.fixe * n / Q + c.km * d


def _candidate_paths(inp, f) -> list:
    """Chemins de la spec 2.2, chacun = liste d'éléments (type, hub, point, canal, délai, flotte).
    Les éléments sont dans l'ordre ; un élément None = chemin sans route (retiré avec raison)."""
    def el(kind, hub, point, delay, canal=None, fleet=None):
        return dict(kind=kind, hub=hub, point=point, delay=delay, canal=canal, fleet=fleet)

    hs, hz, dh = f.hs, f.hz, inp.dh
    col = [el("collecte", hs, f.source_id, dh, fleet=hs)] if f.collecte else []
    if f.depot:
        return [col]
    liv = el("livraison", hz, f.client, 0, fleet=hz)
    paths = []
    ext = [e for e, c in inp.canaux.items() if c.vers_client]
    lou = [e for e, c in inp.canaux.items() if c.entre_hubs]
    if hs == hz:
        paths.append(col + [liv])                                                    # (1)
        paths += [col + [el("canal", hz, f.client, inp.canaux[e].delai, e)] for e in ext]  # (2)
    else:
        n = inp.nav.get((hs, hz))
        if n is not None:
            nv = el("navette", hs, hz, n[1] + dh, fleet=hs)
            paths.append(col + [nv, liv])                                            # (3)
            paths += [col + [nv, el("canal", hz, f.client, inp.canaux[e].delai, e)]  # (6)
                      for e in ext]
        for e in lou:                                                                # (4)
            paths.append(col + [el("louage", hs, hz, inp.canaux[e].delai + dh, e), liv])
        paths += [col + [el("canal", hs, f.client, inp.canaux[e].delai, e)] for e in ext]  # (5)
    return paths


def _windows(inp, f, path):
    """Fenêtres de jours disjointes des tronçons de flotte du chemin (spec 3.6.2).
    Retourne {indice_élément: (jmin, jmax)} ou None si aucune coupure n'est valable."""
    fleet = [i for i, e in enumerate(path) if e["fleet"]]
    if not fleet:
        return {}
    J = inp.J
    j0, jlim = f.j0, f.j0 + f.dmax
    delays = [e["delay"] for e in path]
    S = jlim - j0 - sum(delays)  # marge du chemin (identique pour tous les éléments)
    if S < 0:
        return None
    m = len(fleet)
    default = tuple((q * S) // m for q in range(1, m))
    others = [c for c in combinations_with_replacement(range(S + 1), m - 1) if c != default]
    for cuts in [default] + others:
        s = (0,) + cuts + (S,)
        win, ok = {}, True
        for q, i in enumerate(fleet, start=1):
            e_n = j0 + sum(delays[:i])
            a, b = max(1, e_n + s[q - 1]), min(J, e_n + s[q])
            if a > b or not any(a <= d <= b for d in inp.points[path[i]["point"]]):
                ok = False
                break
            win[i] = (a, b)
        if ok:
            return win
    return None


def _preprocess(inp) -> None:
    """Attache à chaque flux la liste `paths` admissibles (coût, délai, usage des capacités,
    fenêtres) et, le cas échéant, la raison de non-service sans optimisation."""
    for f in inp.flux:
        f.paths, f.raison0 = [], None
        cat = inp.produits.get(f.produit_id)
        if cat is None:
            raise ValueError(f"M4 : produit {f.produit_id} absent de produits.csv")
        if f.collecte:
            if f.source_id not in inp.c_col:
                raise ValueError(f"M4 : coût de collecte manquant pour {f.source_id}")
            if (f.commande_id, "collecte", f.source_id, f.produit_id) in inp.interdits:
                f.raison0 = "collecte_impossible"
                continue
            if not _fleet_route_ok(inp, f.hs, f.source_id):
                f.raison0 = "aucun_chemin"
                continue
        removed = set()
        for path in _candidate_paths(inp, f):
            # 4. sans route (flotte propre ; un canal utilise toujours la ligne camionnette)
            cost, ok = 0.0, True
            for e in path:
                if e["kind"] in ("navette", "livraison") and not _fleet_route_ok(inp, e["hub"], e["point"]):
                    ok = False
                if e["kind"] in ("canal", "louage"):
                    cc = _canal_cost(inp, e["canal"], e["hub"], e["point"], f.Q)
                    if cc is None:
                        ok = False
                    else:
                        e["cout"] = cc
            if not ok:
                removed.add("aucun_chemin")
                continue
            # 2. canal interdit pour une plante fraîche
            if cat == "frais" and any(e["canal"] and not inp.canaux[e["canal"]].frais_ok for e in path):
                removed.add("aucun_chemin")
                continue
            # 3. interdit par R3 : flotte propre après le hub source
            if any(e["kind"] in ("navette", "livraison")
                   and (f.commande_id, f.produit_id) in inp.interdits_fl
                   for e in path):
                removed.add("aucun_chemin")
                continue
            # 1. trop lent
            delta = sum(e["delay"] for e in path)
            if not f.depot and delta > f.dmax:
                removed.add("delai")
                continue
            win = _windows(inp, f, path) if not f.depot else _depot_window(inp, f, path)
            if win is None:
                removed.add("delai")
                continue
            # coût DT/kg
            for e in path:
                if e["kind"] == "collecte":
                    cost += inp.c_col[f.source_id] + inp.mu
                elif e["kind"] == "navette":
                    cost += inp.nav[(e["hub"], e["point"])][0] + inp.mu
                elif e["kind"] == "louage":
                    cost += e["cout"] + inp.mu
                elif e["kind"] == "canal":
                    cost += e["cout"]
                elif e["kind"] == "livraison":
                    if (e["hub"], f.zone) not in inp.c_liv:
                        raise ValueError(f"M4 : coût de livraison manquant pour ({e['hub']}, {f.zone})")
                    cost += inp.c_liv[(e["hub"], f.zone)]
            fl, tr = defaultdict(int), defaultdict(int)
            for e in path:
                if e["fleet"]:
                    fl[e["fleet"]] += 1
                if e["kind"] == "collecte":
                    tr[e["hub"]] += 1
                if e["kind"] in ("navette", "louage"):
                    tr[e["point"]] += 1
            f.paths.append(SimpleNamespace(
                els=path, cost=cost, fleet=dict(fl), trait=dict(tr), win=win,
                canaux=[e["canal"] for e in path if e["canal"]]))
        if not f.paths:
            f.raison0 = "delai" if "delai" in removed else "aucun_chemin"


def _depot_window(inp, f, path):
    """Un dépôt n'a pas de date limite : fenêtre [1, jours_ouvres] (3.6.2)."""
    ok = any(1 <= d <= inp.J for d in inp.points[path[0]["point"]])
    return {0: (1, inp.J)} if ok else None


# --------------------------------------------------------------------------- #
# Modèle PL
# --------------------------------------------------------------------------- #
def _solve(inp) -> SimpleNamespace:
    m = gp.Model("M4")
    m.Params.OutputFlag = 0
    m.Params.Method = 1  # simplexe dual : base finale propre pour les prix d'ombre
    if "time_limit_s" in inp.P:
        m.Params.TimeLimit = inp.P["time_limit_s"]

    x, u = {}, {}
    canal_t, fleet_t, trait_t = defaultdict(list), defaultdict(list), defaultdict(list)
    obj = gp.LinExpr()
    for k, f in enumerate(inp.flux):
        u[k] = m.addVar(lb=0, name=f"u[{k}]")
        obj += inp.pi * u[k]
        if f.raison0:
            m.addConstr(u[k] == f.Q, name=f"flux[{k}]")  # flux déjà écarté au prétraitement
            continue
        terms = []
        for r, p in enumerate(f.paths):
            v = x[k, r] = m.addVar(lb=0, name=f"x[{k},{r}]")
            obj += p.cost * v
            terms.append(v)
            for e in p.canaux:
                canal_t[e].append(v)
            for h, n in p.fleet.items():
                fleet_t[h].append((v, n))
            for h, n in p.trait.items():
                trait_t[h].append((v, n))
        m.addConstr(gp.quicksum(terms) + u[k] == f.Q, name=f"flux[{k}]")

    c_canal = {e: m.addConstr(gp.quicksum(canal_t[e]) <= inp.canaux[e].cap, name=f"canal[{e}]")
               for e in inp.canaux}
    hubs = sorted(set(inp.hubs) | set(fleet_t) | set(trait_t))
    c_fl = {h: m.addConstr(gp.quicksum(n * v for v, n in fleet_t[h]) <= inp.k_fl.get(h, 0.0),
                           name=f"flotte[{h}]") for h in hubs}
    c_tr = {h: m.addConstr(gp.quicksum(n * v for v, n in trait_t[h]) <= inp.hubs.get(h, 0.0),
                           name=f"traitement[{h}]") for h in hubs}
    m.setObjective(obj, GRB.MINIMIZE)
    m.optimize()
    if m.Status != GRB.OPTIMAL:
        raise RuntimeError(f"M4 : le PL n'est pas optimal (statut Gurobi {m.Status})")

    # Gurobi minimise : Pi <= 0 pour une contrainte <= ; le gain d'un kg de capacité est -Pi.
    ombre = ([("canal", e, -c.Pi) for e, c in c_canal.items()]
             + [("flotte_hub", h, -c.Pi) for h, c in c_fl.items()]
             + [("traitement_hub", h, -c.Pi) for h, c in c_tr.items()])
    xv = {key: v.X for key, v in x.items()}
    uv = {k: v.X for k, v in u.items()}
    cost = sum(inp.flux[k].paths[r].cost * q for (k, r), q in xv.items())
    return SimpleNamespace(x=xv, u=uv, ombre=ombre, cout=cost, obj=m.ObjVal, hubs=hubs)


# --------------------------------------------------------------------------- #
# Post-traitement : arrêts pour M5, canaux, non servis, KPI
# --------------------------------------------------------------------------- #
def _group(legs: list, points: dict) -> list:
    """Regroupement glouton (3.6.3) : par (point, type, hub, produit), tri par jour_max puis
    jour_min ; un groupe s'agrandit tant que l'intersection des fenêtres contient un jour de
    `jours_disponibles` du point (garantie du catalogue : une intersection non vide mais sans
    jour disponible rendrait l'arrêt infaisable pour M5), sinon on ouvre un nouveau groupe."""
    by_key = defaultdict(list)
    for lg in legs:
        by_key[(lg["point"], lg["type"], lg["hub"], lg["produit"])].append(lg)
    groups = []
    for key in sorted(by_key):
        cur = None
        for lg in sorted(by_key[key], key=lambda g: (g["jmax"], g["jmin"], g["cmd"])):
            lo, hi = (max(cur["jmin"], lg["jmin"]), min(cur["jmax"], lg["jmax"])) if cur else (1, 0)
            if cur and any(lo <= d <= hi for d in points[key[0]]):
                cur["jmin"], cur["jmax"] = lo, hi
                cur["legs"].append(lg)
            else:
                cur = dict(key=key, jmin=lg["jmin"], jmax=lg["jmax"], legs=[lg])
                groups.append(cur)
    return groups


def _write_outputs(inp, res, data_dir: Path) -> dict:
    t = inp.t
    legs, canaux = [], defaultdict(lambda: [0.0, 0.0])
    kg_mode = defaultdict(float)
    for (k, r), q in sorted(res.x.items()):
        if q <= EPS:
            continue
        f, p = inp.flux[k], inp.flux[k].paths[r]
        for i, e in enumerate(p.els):
            if e["fleet"]:
                lo, hi = p.win[i]
                legs.append(dict(point=e["point"], type=e["kind"], hub=e["fleet"],
                                 produit=f.produit_id, cmd=f.commande_id, st=f.source_type,
                                 sid=f.source_id, age=f.classe_age, q=q, jmin=lo, jmax=hi))
                kg_mode["navette" if e["kind"] == "navette" else "flotte"] += q
            else:
                if e["kind"] in ("canal", "louage"):
                    cc = canaux[(f.commande_id, e["canal"], e["hub"])]
                    cc[0] += q
                    cc[1] += q * e["cout"]
                    kg_mode[e["canal"]] += q

    rows_pts, rows_tr = [], []
    for n, g in enumerate(_group(legs, inp.points), start=1):
        lid = f"L{n:04d}"
        point, typ, hub, prod = g["key"]
        agg = defaultdict(float)
        for lg in g["legs"]:
            agg[(lg["cmd"], lg["st"], lg["sid"], lg["age"])] += lg["q"]
        rows_tr += [(t, lid, typ, c, st, sid, age, prod, round(q, 6))
                    for (c, st, sid, age), q in sorted(agg.items())]
        cmds = sorted({c for c, *_ in agg})
        rows_pts.append((t, lid, point, typ, hub, prod, ";".join(cmds),
                         round(sum(round(q, 6) for q in agg.values()), 6), g["jmin"], g["jmax"],
                         int(inp.produits[prod] == "frais")))

    rows_ce = [(t, c, e, h, round(q, 6), round(cout, 2))
               for (c, e, h), (q, cout) in sorted(canaux.items())]

    rows_ns = []
    for k, f in enumerate(inp.flux):
        kg = res.u[k]
        if kg > EPS:
            rows_ns.append((t, f.commande_id, f.source_type, f.source_id, f.produit_id,
                            f.classe_age, round(kg, 6), f.raison0 or "capacite"))

    rows_po = [(t, c, e, round(v, 6) if abs(v) > 1e-9 else 0.0) for c, e, v in res.ombre]

    use_fl, use_tr, use_ca = defaultdict(float), defaultdict(float), defaultdict(float)
    for (k, r), q in res.x.items():
        p = inp.flux[k].paths[r]
        for h, n in p.fleet.items():
            use_fl[h] += n * q
        for h, n in p.trait.items():
            use_tr[h] += n * q
        for e in p.canaux:
            use_ca[e] += q
    kpi = [(t, "cout_estime_total", "", round(res.cout, 2), "DT")]
    kpi += [(t, "kg_par_mode", m_, round(kg_mode.get(m_, 0.0), 6), "kg")
            for m_ in ["flotte", "navette", "POSTE", "TRANSP", "LOUAGE"]]
    kpi += [(t, "utilisation_flotte", h, round(use_fl[h] / inp.k_fl[h], 6) if inp.k_fl.get(h) else 0.0, "0-1")
            for h in res.hubs]
    kpi += [(t, "utilisation_traitement", h, round(use_tr[h] / inp.hubs[h], 6) if inp.hubs.get(h) else 0.0, "0-1")
            for h in res.hubs]
    kpi += [(t, "utilisation_canal", e, round(use_ca[e] / c.cap, 6) if c.cap else 0.0, "0-1")
            for e, c in inp.canaux.items()]
    kpi.append((t, "kg_non_servis", "", round(sum(r[6] for r in rows_ns), 6), "kg"))

    for name, rows, cols in [("points_M4.csv", rows_pts, COLS_POINTS),
                             ("troncons_M4.csv", rows_tr, COLS_TRONCONS),
                             ("canaux_externes.csv", rows_ce, COLS_CANAUX),
                             ("non_servis_M4.csv", rows_ns, COLS_NON_SERVIS),
                             ("prix_ombre.csv", rows_po, COLS_PRIX_OMBRE),
                             ("kpi_M4.csv", kpi, COLS_KPI)]:
        _write_weekly(data_dir / name, rows, t, cols)

    return dict(semaine=t, cout_estime=res.cout, objectif=res.obj, n_flux=len(inp.flux),
                n_lignes=len(rows_pts), kg_non_servis=sum(r[6] for r in rows_ns),
                kg_par_mode=dict(kg_mode))


def run_M4(semaine: int, data_dir: str | Path = DATA_DIR) -> dict:
    """Lit les entrées dans data_dir, résout M4 pour la semaine donnée et écrit les sorties
    dans data_dir. Retourne un résumé (utile à R3 et aux tests)."""
    data_dir = Path(data_dir)
    inp = _load_inputs(int(semaine), data_dir)
    _preprocess(inp)
    return _write_outputs(inp, _solve(inp), data_dir)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="M4 · Flux et canaux")
    ap.add_argument("semaine", type=int)
    ap.add_argument("--data", default=str(DATA_DIR))
    a = ap.parse_args()
    print(run_M4(a.semaine, a.data))
