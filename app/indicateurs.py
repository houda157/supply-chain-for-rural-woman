"""Agrégats d'affichage de l'interface : sommes, moyennes, filtres et jointures sur les fichiers du run.

Aucun calcul de module ici : pas d'optimisation, pas de coût recalculé. Une valeur absente vaut None
et s'affiche « indisponible », jamais 0. Seule exception documentée : le revenu d'affichage des
productrices (prix catalogue × (1 − commission) × kg vendus), marqué « calcul d'affichage ».
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import pandas as pd

import fichiers as F

INDISPONIBLE = "indisponible"

# --------------------------------------------------------------------------- couleurs
EMERAUDE = "#10b981"
ARDOISE = "#64748b"
ACCENT = "#2563eb"
ALERTE = "#dc2626"
ATTENTION = "#d97706"
TEXTE = "#1a1a1a"
LIGNE = "#e3e3e3"
SECOURS = "#f97316"
NAVETTE = "#6d28d9"
PALETTE_HUBS = ["#1d4ed8", "#c026d3", "#0f766e", "#ca8a04", "#7f1d1d", "#0891b2"]
COULEURS_CANAUX = {"POSTE": "#db2777", "TRANSP": "#4f46e5", "LOUAGE": "#a16207"}
SANS_HUB = "#94a3b8"


# --------------------------------------------------------------------------- outils
def _ok(df: pd.DataFrame, *cols: str) -> bool:
    return not df.empty and all(c in df.columns for c in cols)


def _num(v) -> float | None:
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(f) else f


def fmt(v, unite: str = "", pct: bool = False, dec: int = 1) -> str:
    """Texte d'affichage ; None ou NaN -> « indisponible »."""
    f = _num(v)
    if f is None:
        return INDISPONIBLE
    if pct:
        return f"{f:.0%}".replace("%", " %")
    s = f"{f:,.{dec}f}".replace(",", " ").replace(".", ",")
    return f"{s} {unite}".strip()


def heure(minutes) -> str:
    f = _num(minutes)
    return INDISPONIBLE if f is None else f"{int(f) // 60:02d}:{int(f) % 60:02d}"


def somme(df: pd.DataFrame, col: str) -> float | None:
    """Somme d'une colonne ; None si le fichier ou la colonne manque (0 seulement si lignes à 0)."""
    if not _ok(df, col):
        return None
    return float(pd.to_numeric(df[col], errors="coerce").fillna(0).sum())


# --------------------------------------------------------------------------- run : listes
def semaines(run) -> list[int]:
    """Semaines présentes dans tournees.csv (sélecteur de la barre latérale)."""
    t = F.lire(run, F.TOURNEES)
    if not _ok(t, "semaine"):
        t = F.lire(run, F.kpi("M2"))
    if not _ok(t, "semaine"):
        return []
    return sorted(int(s) for s in t["semaine"].dropna().unique())


def jours_ouvres(run) -> int | None:
    v = F.parametre(run, "jours_ouvres")
    return int(v) if v else None


def scenarios_m1(run) -> list[str]:
    sc = F.lire(run, F.SCENARIOS_M1)
    ids = list(sc["scenario_id"]) if _ok(sc, "scenario_id") else []
    return ["S0"] + [s for s in ids if s and s != "S0"]


def noms_points(run) -> dict[str, str]:
    p = F.lire(run, F.POINTS)
    return dict(zip(p["point_id"], p["nom"])) if _ok(p, "point_id", "nom") else {}


def coords(run) -> dict[str, tuple[float, float]]:
    p = F.lire(run, F.POINTS)
    if not _ok(p, "point_id", "lat", "lon"):
        return {}
    p = p.dropna(subset=["lat", "lon"])
    return {r.point_id: (float(r.lat), float(r.lon)) for r in p.itertuples()}


def couleurs_hubs(run) -> dict[str, str]:
    h = F.lire(run, F.HUBS)
    ids = sorted(h["hub_id"]) if _ok(h, "hub_id") else []
    return {hid: PALETTE_HUBS[i % len(PALETTE_HUBS)] for i, hid in enumerate(ids)}


def hub_des_zones(run) -> dict[str, str]:
    az = F.lire(run, F.AFFECTATION_ZONES)
    return dict(zip(az["zone_id"], az["hub_id"])) if _ok(az, "zone_id", "hub_id") else {}


def hub_des_productrices(run) -> dict[str, str]:
    ap = F.lire(run, F.AFFECTATION_PRODUCTRICES)
    return dict(zip(ap["productrice_id"], ap["hub_id"])) if _ok(ap, "productrice_id", "hub_id") else {}


def client_des_commandes(run) -> dict[str, str]:
    c = F.lire(run, F.COMMANDES)
    return dict(zip(c["commande_id"], c["client_id"])) if _ok(c, "commande_id", "client_id") else {}


def chemins(run) -> dict | None:
    """{(from_id, to_id, type_vehicule): [[lat, lon], …]} si chemins.json existe, sinon None."""
    p = F.chemin(run, F.CHEMINS)
    if p is None or not p.exists():
        return None
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return None
    return {(d["from_id"], d["to_id"], d.get("type_vehicule", "camionnette")): d["coords"]
            for d in data if {"from_id", "to_id", "coords"} <= set(d)}


# --------------------------------------------------------------------------- KPI
def kpi_lignes(run, module: str, indicateur: str, semaine: int | None = None) -> pd.DataFrame:
    k = F.lire(run, F.kpi(module), semaine)
    if not _ok(k, "indicateur", "valeur"):
        return pd.DataFrame()
    return k[k["indicateur"] == indicateur]


def kpi_valeur(run, module: str, indicateur: str, semaine: int | None = None,
               element: str | None = None, agg: str = "sum") -> float | None:
    """Valeur d'un indicateur (somme ou moyenne d'affichage des éléments si `element` est None)."""
    k = kpi_lignes(run, module, indicateur, semaine)
    if k.empty:
        return None
    if element is not None:
        k = k[k["element_id"] == element]
    v = pd.to_numeric(k["valeur"], errors="coerce").dropna()
    if v.empty:
        return None
    return float(v.mean() if agg == "mean" else v.sum())


def kpi_par_element(run, module: str, indicateur: str, semaine: int | None = None) -> pd.DataFrame:
    k = kpi_lignes(run, module, indicateur, semaine)
    return k[["semaine", "element_id", "valeur"]] if _ok(k, "semaine", "element_id") else pd.DataFrame()


# --------------------------------------------------------------------------- couches de la carte
def hubs_ouverts(run) -> pd.DataFrame:
    h, p = F.lire(run, F.HUBS), F.lire(run, F.POINTS)
    if not _ok(h, "hub_id") or not _ok(p, "point_id", "lat", "lon"):
        return pd.DataFrame()
    p = p[p["type_point"] == "hub"][["point_id", "nom", "lat", "lon"]] if "type_point" in p else p
    out = h.merge(p, left_on="hub_id", right_on="point_id", how="left")
    return out.dropna(subset=["lat", "lon"])


def sites_non_retenus(run) -> list[dict]:
    s, h, p = F.lire(run, F.SITES_HUBS), F.lire(run, F.HUBS), F.lire(run, F.POINTS)
    if not _ok(s, "hub_id"):
        return []
    ouverts = set(h["hub_id"]) if _ok(h, "hub_id") else set()
    xy, noms = coords(run), noms_points(run)
    out = []
    for hid, g in s[~s["hub_id"].isin(ouverts)].groupby("hub_id", sort=True):
        cols = [c for c in ("option_construction", "capex_dt", "opex_fixe_dt_an", "capacite_stockage_kg",
                            "capacite_traitement_kg_semaine") if c in g.columns]
        out.append({"hub_id": hid, "nom": noms.get(hid, ""), "xy": xy.get(hid),
                    "options": g[cols].reset_index(drop=True)})
    return out


def acces_4x4_seulement(run) -> set[str]:
    """Points dont toutes les lignes camionnette de matrices.csv qui y mènent ont accessible = 0."""
    m = F.lire(run, F.MATRICES)
    if not _ok(m, "to_id", "type_vehicule", "accessible"):
        return set()
    c = m[m["type_vehicule"] == "camionnette"]
    acc = c.groupby("to_id")["accessible"].max()
    return set(acc[acc == 0].index)


def kg_vendus(run, semaine: int | None) -> dict[str, float]:
    a = F.lire(run, F.AFFECTATIONS_M2, semaine)
    if not _ok(a, "source_type", "source_id", "quantite_kg"):
        return {}
    a = a[a["source_type"] == "productrice"]
    return a.groupby("source_id")["quantite_kg"].sum().to_dict()


def kg_deposes(run, semaine: int | None) -> dict[str, float]:
    t = F.lire(run, F.TRANSFERTS_M3, semaine)
    if not _ok(t, "productrice_id", "quantite_kg"):
        return {}
    return t.groupby("productrice_id")["quantite_kg"].sum().to_dict()


def productrices(run, semaine: int | None) -> pd.DataFrame:
    p = F.lire(run, F.POINTS)
    if not _ok(p, "point_id", "type_point", "lat", "lon"):
        return pd.DataFrame()
    p = p[p["type_point"] == "productrice"].copy()
    hubs = hub_des_productrices(run)
    a_ok = F.existe(run, F.AFFECTATIONS_M2)
    t_ok = F.existe(run, F.TRANSFERTS_M3)
    v, d = kg_vendus(run, semaine), kg_deposes(run, semaine)
    p["hub_id"] = p["point_id"].map(hubs).fillna("")
    p["kg_vendus"] = p["point_id"].map(lambda x: v.get(x, 0.0) if a_ok else None)
    p["kg_deposes"] = p["point_id"].map(lambda x: d.get(x, 0.0) if t_ok else None)
    p["acces_4x4"] = p["point_id"].isin(acces_4x4_seulement(run))
    return p


def kg_livres_clients(run, semaine: int | None) -> dict[str, float] | None:
    """kg livrés par la flotte (cout_reel_points, livraison) + kg expédiés par canal, par client."""
    cr, ce = F.lire(run, F.COUT_REEL_POINTS, semaine), F.lire(run, F.CANAUX_EXTERNES, semaine)
    if not F.existe(run, F.COUT_REEL_POINTS) and not F.existe(run, F.CANAUX_EXTERNES):
        return None
    out: dict[str, float] = {}
    if _ok(cr, "type_arret", "point_id", "quantite_kg"):
        for k, v in cr[cr["type_arret"] == "livraison"].groupby("point_id")["quantite_kg"].sum().items():
            out[k] = out.get(k, 0.0) + float(v)
    if _ok(ce, "commande_id", "quantite_kg"):
        cli = client_des_commandes(run)
        for r in ce.itertuples():
            c = cli.get(r.commande_id)
            if c:
                out[c] = out.get(c, 0.0) + float(r.quantite_kg)
    return out


def clients(run, semaine: int | None) -> pd.DataFrame:
    p = F.lire(run, F.POINTS)
    if not _ok(p, "point_id", "type_point", "lat", "lon"):
        return pd.DataFrame()
    p = p[p["type_point"] == "client"].copy()
    zh = hub_des_zones(run)
    p["hub_id"] = p["zone_id"].map(zh).fillna("") if "zone_id" in p else ""
    liv = kg_livres_clients(run, semaine)
    p["kg_livres"] = p["point_id"].map(lambda x: None if liv is None else liv.get(x, 0.0))
    return p


def tournees_jour(run, semaine: int, jour: int) -> list[dict]:
    """Une entrée par (véhicule, instance) du jour, arrêts dans l'ordre de `rang`."""
    t = F.lire(run, F.TOURNEES, semaine)
    if not _ok(t, "jour", "vehicule_id", "instance", "rang", "point_id"):
        return []
    t = t[t["jour"] == int(jour)]
    fl = F.lire(run, F.FLOTTE)
    types = dict(zip(fl["vehicule_id"], fl["type_vehicule"])) if _ok(fl, "vehicule_id", "type_vehicule") else {}
    xy = coords(run)
    out = []
    for (veh, inst), g in t.groupby(["vehicule_id", "instance"], sort=True):
        g = g.sort_values("rang")
        hub = g["hub_id"].iloc[0] if "hub_id" in g else ""
        ids = list(g["point_id"])
        out.append({
            "vehicule_id": veh, "instance": inst, "hub_id": hub,
            "type_vehicule": types.get(veh, ""), "points": ids,
            "xy": [xy[i] for i in ids if i in xy],
            "depart": g["heure_arrivee_min"].iloc[0] if "heure_arrivee_min" in g else None,
            "retour": g["heure_arrivee_min"].iloc[-1] if "heure_arrivee_min" in g else None,
            "charge_max": g["charge_apres_kg"].max() if "charge_apres_kg" in g else None,
            "nb_arrets": int(sum(1 for i in ids if i != hub)),
        })
    return out


def trace(tournee: dict, run, routes: dict | None) -> list:
    """Coordonnées à tracer : chemins.json si présent pour chaque tronçon, sinon segments droits."""
    if not routes:
        return tournee["xy"]
    xy, pts, out = coords(run), tournee["points"], []
    tv = "4x4" if tournee.get("type_vehicule") == "4x4" else "camionnette"
    for a, b in zip(pts, pts[1:]):
        seg = routes.get((a, b, tv))
        if seg:
            out.extend([tuple(c) for c in seg])
        elif a in xy and b in xy:
            out.extend([xy[a], xy[b]])
    return out


def navettes(run, semaine: int) -> pd.DataFrame:
    p = F.lire(run, F.POINTS_M4, semaine)
    if not _ok(p, "type_arret", "point_id", "hub_id"):
        return pd.DataFrame()
    return p[p["type_arret"] == "navette"]


def tarif_navette(run, semaine: int, origine: str, destination: str) -> float | None:
    c = F.lire(run, F.COUTS_NAVETTE, semaine)
    if not _ok(c, "hub_origine_id", "hub_destination_id", "cout_dt_kg"):
        return None
    v = c[(c["hub_origine_id"] == origine) & (c["hub_destination_id"] == destination)]["cout_dt_kg"]
    return float(v.iloc[0]) if len(v) else None


def envois_canaux(run, semaine: int) -> pd.DataFrame:
    ce = F.lire(run, F.CANAUX_EXTERNES, semaine)
    if not _ok(ce, "commande_id", "hub_id", "canal_id"):
        return pd.DataFrame()
    ce = ce.copy()
    ce["client_id"] = ce["commande_id"].map(client_des_commandes(run))
    return ce


def non_servis(run, semaine: int) -> pd.DataFrame:
    """Une ligne par point non servi : raisons, kg, commandes (M4 : client ou productrice du dépôt ; M5)."""
    rows = []
    n5 = F.lire(run, F.NON_SERVIS_M5, semaine)
    if _ok(n5, "point_id"):
        for r in n5.itertuples():
            rows.append({"point_id": r.point_id, "module": "M5", "raison": getattr(r, "raison", ""),
                         "kg": _num(getattr(r, "quantite_kg", None)),
                         "commandes": str(getattr(r, "commande_ids", ""))})
    n4 = F.lire(run, F.NON_SERVIS_M4, semaine)
    if _ok(n4, "commande_id"):
        cli = client_des_commandes(run)
        for r in n4.itertuples():
            cid = str(r.commande_id)
            if cid.startswith("DEPOT-"):
                pt = cid.split("-")[1] if cid.count("-") >= 2 else ""
            else:
                pt = cli.get(cid, "")
            if pt:
                rows.append({"point_id": pt, "module": "M4", "raison": getattr(r, "raison", ""),
                             "kg": _num(getattr(r, "kg_non_servis", None)), "commandes": cid})
    if not rows:
        return pd.DataFrame(columns=["point_id", "modules", "raisons", "kg", "commandes"])
    df = pd.DataFrame(rows)
    return df.groupby("point_id").agg(
        modules=("module", lambda s: ", ".join(sorted(set(s)))),
        raisons=("raison", lambda s: ", ".join(sorted(set(map(str, s))))),
        kg=("kg", lambda s: s.dropna().sum() if s.notna().any() else None),
        commandes=("commandes", lambda s: "; ".join(s)),
    ).reset_index()


def secours(run, scenario: str) -> pd.DataFrame:
    a = F.lire(run, F.AFFECTATION_SCENARIOS_M1)
    if scenario == "S0" or not _ok(a, "scenario_id", "type_element", "element_id", "hub_id"):
        return pd.DataFrame()
    return a[a["scenario_id"] == scenario]


# --------------------------------------------------------------------------- panneau d'inspection
def resume_run(run, semaine: int) -> dict:
    return {"nb_hubs": kpi_valeur(run, "M1", "nb_hubs"),
            "cout_m1": kpi_valeur(run, "M1", "cout_total_dt"),
            "taux_service": kpi_valeur(run, "M2", "taux_service", semaine) if semaine is not None else None}


def inspecter_hub(run, hub: str, semaine: int, jour: int) -> dict:
    h = F.lire(run, F.HUBS)
    ligne = h[h["hub_id"] == hub] if _ok(h, "hub_id") else pd.DataFrame()
    cap = ligne["capacite_traitement_kg_semaine"].iloc[0] if _ok(ligne, "capacite_traitement_kg_semaine") else None
    ap = F.lire(run, F.AFFECTATION_PRODUCTRICES)
    nb_p = int((ap["hub_id"] == hub).sum()) if _ok(ap, "hub_id") else None
    st_ = F.lire(run, F.STOCK_HUBS, semaine + 1)  # stock au début de la semaine suivante
    stock = float(st_.loc[st_["hub_id"] == hub, "kg"].sum()) if _ok(st_, "hub_id", "kg") else None
    tours = [t for t in tournees_jour(run, semaine, jour) if t["hub_id"] == hub]
    tab = pd.DataFrame([{"véhicule": t["vehicule_id"], "instance": t["instance"],
                         "départ": heure(t["depart"]), "retour": heure(t["retour"]),
                         "charge max (kg)": fmt(t["charge_max"]), "arrêts": t["nb_arrets"]} for t in tours])
    po = F.lire(run, F.PRIX_OMBRE, semaine)
    po = po[po["element_id"] == hub][["contrainte", "valeur_dt_kg"]] if _ok(po, "element_id", "contrainte") else pd.DataFrame()
    return {
        "option": ligne["option_construction"].iloc[0] if _ok(ligne, "option_construction") else None,
        "capacite_traitement": cap,
        "util_traitement": kpi_valeur(run, "M4", "utilisation_traitement", semaine, hub),
        "util_flotte": kpi_valeur(run, "M4", "utilisation_flotte", semaine, hub),
        "nb_productrices": nb_p, "stock": stock, "tournees": tab, "prix_ombre": po,
        "cout_collecte_kg": kpi_valeur(run, "M1", "cout_collecte_estime_kg", None, hub),
    }


def inspecter_site(run, hub: str) -> pd.DataFrame:
    for s in sites_non_retenus(run):
        if s["hub_id"] == hub:
            return s["options"]
    return pd.DataFrame()


def inspecter_productrice(run, pid: str, semaine: int) -> dict:
    v, d = kg_vendus(run, semaine), kg_deposes(run, semaine)
    t = F.lire(run, F.TOURNEES, semaine)
    visites = None
    if _ok(t, "point_id", "instance"):
        visites = int(((t["point_id"] == pid) & (t["instance"] == "collecte")).sum())
    ns = non_servis(run, semaine)
    ns = ns[ns["point_id"] == pid]
    return {"hub": hub_des_productrices(run).get(pid),
            "kg_vendus": v.get(pid, 0.0) if F.existe(run, F.AFFECTATIONS_M2) else None,
            "kg_deposes": d.get(pid, 0.0) if F.existe(run, F.TRANSFERTS_M3) else None,
            "visites": visites, "non_servi": ns}


def inspecter_client(run, cid: str, semaine: int) -> dict:
    p = F.lire(run, F.POINTS)
    zone = p.loc[p["point_id"] == cid, "zone_id"].iloc[0] if _ok(p, "point_id", "zone_id") and (p["point_id"] == cid).any() else None
    c = F.lire(run, F.COMMANDES, semaine)
    cmd = c[c["client_id"] == cid] if _ok(c, "client_id") else pd.DataFrame()
    modes = []
    pm = F.lire(run, F.POINTS_M4, semaine)
    if _ok(pm, "point_id", "type_arret") and ((pm["point_id"] == cid) & (pm["type_arret"] == "livraison")).any():
        modes.append("flotte propre")
    ce = envois_canaux(run, semaine)
    if _ok(ce, "client_id") and (ce["client_id"] == cid).any():
        modes += sorted(set(ce.loc[ce["client_id"] == cid, "canal_id"]))
    ns = non_servis(run, semaine)
    liv = kg_livres_clients(run, semaine)
    return {"zone": zone, "hub": hub_des_zones(run).get(zone) if zone else None,
            "commandes": cmd, "modes": modes, "non_servi": ns[ns["point_id"] == cid],
            "kg_livres": None if liv is None else liv.get(cid, 0.0)}


# --------------------------------------------------------------------------- tableau de bord
def tableau_de_bord(run, semaine: int) -> dict[str, list[tuple[str, str]]]:
    k = lambda m, i, s=semaine, **kw: kpi_valeur(run, m, i, s, **kw)  # noqa: E731
    return {
        "M1": [("Coût total", fmt(k("M1", "cout_total_dt", None), "DT", dec=0)),
               ("Hubs ouverts", fmt(k("M1", "nb_hubs", None), dec=0)),
               ("Couverture de l'offre", fmt(k("M1", "couverture_offre", None), pct=True)),
               ("Couverture de la demande", fmt(k("M1", "couverture_demande", None), pct=True))],
        "M2": [("Taux de service", fmt(k("M2", "taux_service"), pct=True)),
               ("Coût estimé", fmt(k("M2", "cout_estime_total"), "DT", dec=0)),
               ("Part vendue depuis le stock", fmt(k("M2", "part_vente_stock"), pct=True))],
        "M3": [("kg déposés", fmt(k("M3", "kg_deposes"), "kg")),
               ("Stock total", fmt(k("M3", "stock_total_kg"), "kg")),
               ("kg perdus", fmt(k("M3", "kg_perdus"), "kg"))],
        "M4": [("Coût estimé", fmt(k("M4", "cout_estime_total"), "DT", dec=0)),
               ("kg non servis", fmt(k("M4", "kg_non_servis"), "kg"))],
        "M5": [("Coût total", fmt(k("M5", "cout_total_dt"), "DT", dec=0)),
               ("Distance", fmt(k("M5", "km_total"), "km", dec=0)),
               ("Véhicules utilisés (véhicule × jour)", fmt(k("M5", "nb_vehicules_jour"), dec=0)),
               ("Arrêts non servis", fmt(k("M5", "nb_arrets_non_servis"), dec=0))],
        "M6": [("Recette de frais prévue", fmt(k("M6", "recette_frais_prevue"), "DT", dec=0)),
               ("Recette de commission prévue", fmt(k("M6", "recette_commission_prevue"), "DT", dec=0)),
               ("Budget promo utilisé", fmt(k("M6", "budget_promo_utilise"), "DT", dec=0))],
    }


def kg_par_mode(run, semaine: int) -> pd.DataFrame:
    k = kpi_par_element(run, "M4", "kg_par_mode", semaine)
    return k.set_index("element_id")[["valeur"]].rename(columns={"valeur": "kg"}) if not k.empty else k


def series_hebdo(run) -> dict[str, pd.DataFrame]:
    """Courbes par semaine (index = semaine)."""
    def serie(module, ind, agg="sum"):
        k = kpi_lignes(run, module, ind)
        if not _ok(k, "semaine"):
            return pd.Series(dtype=float)
        k = k.assign(valeur=pd.to_numeric(k["valeur"], errors="coerce"))
        g = k.groupby("semaine")["valeur"]
        return g.mean() if agg == "mean" else g.sum()

    out = {}
    c = pd.DataFrame({"M4 coût estimé (DT)": serie("M4", "cout_estime_total"),
                      "M5 coût total (DT)": serie("M5", "cout_total_dt")})
    out["couts"] = c.dropna(how="all")
    out["service"] = pd.DataFrame({"taux de service M2": serie("M2", "taux_service")}).dropna(how="all")
    ns5 = F.lire(run, F.NON_SERVIS_M5)
    s5 = ns5.groupby("semaine")["quantite_kg"].sum() if _ok(ns5, "semaine", "quantite_kg") else pd.Series(dtype=float)
    s4 = serie("M4", "kg_non_servis")
    ns = pd.DataFrame({"M4 kg non servis": s4})
    if F.existe(run, F.NON_SERVIS_M5):
        ns["M5 kg non servis"] = s5.reindex(ns.index).fillna(0.0) if len(ns) else s5
    out["non_servis"] = ns.dropna(how="all")
    uf = kpi_lignes(run, "M4", "utilisation_flotte")
    out["flotte"] = (uf.assign(valeur=pd.to_numeric(uf["valeur"], errors="coerce"))
                     .pivot_table(index="semaine", columns="element_id", values="valeur", aggfunc="sum")
                     if _ok(uf, "semaine", "element_id") else pd.DataFrame())
    for k_, v in out.items():
        if len(v):
            v.index = v.index.astype(int)
    return out


def prix_ombre_non_nuls(run, semaine: int) -> pd.DataFrame:
    po = F.lire(run, F.PRIX_OMBRE, semaine)
    if not _ok(po, "valeur_dt_kg"):
        return pd.DataFrame()
    return po[po["valeur_dt_kg"].abs() > 1e-9].sort_values("valeur_dt_kg", ascending=False).reset_index(drop=True)


# --------------------------------------------------------------------------- productrices
def table_productrices(run) -> pd.DataFrame:
    """Sur toutes les semaines du run : kg déclarés, vendus, déposés, part vendue, revenu d'affichage."""
    p = F.lire(run, F.POINTS)
    if not _ok(p, "point_id", "type_point"):
        return pd.DataFrame()
    ids = p[p["type_point"] == "productrice"][["point_id", "nom"]].rename(columns={"point_id": "productrice_id"})
    sem = semaines(run)
    o = F.lire(run, F.OFFRES)
    a = F.lire(run, F.AFFECTATIONS_M2)
    t = F.lire(run, F.TRANSFERTS_M3)
    out = ids.copy()
    out["hub"] = out["productrice_id"].map(hub_des_productrices(run))
    if _ok(o, "productrice_id", "semaine", "kg_declares"):
        o = o[o["semaine"].isin(sem)]
        out["kg déclarés"] = out["productrice_id"].map(o.groupby("productrice_id")["kg_declares"].sum()).fillna(0.0)
    else:
        out["kg déclarés"] = None
    if _ok(a, "source_type", "source_id", "quantite_kg"):
        ap = a[a["source_type"] == "productrice"]
        out["kg vendus"] = out["productrice_id"].map(ap.groupby("source_id")["quantite_kg"].sum()).fillna(0.0)
    else:
        ap, out["kg vendus"] = pd.DataFrame(), None
    if _ok(t, "productrice_id", "quantite_kg"):
        out["kg déposés"] = out["productrice_id"].map(t.groupby("productrice_id")["quantite_kg"].sum()).fillna(0.0)
    else:
        out["kg déposés"] = None
    dec = pd.to_numeric(out["kg déclarés"], errors="coerce")
    ven = pd.to_numeric(out["kg vendus"], errors="coerce")
    out["part vendue"] = (ven / dec).where(dec > 0)
    out["revenu d’affichage (DT)"] = out["productrice_id"].map(revenus_affichage(run, ap))
    return out.reset_index(drop=True)


def revenus_affichage(run, ap: pd.DataFrame) -> dict[str, float | None]:
    """Calcul d'affichage : Σ prix catalogue × (1 − commission du produit la semaine de vente) × kg vendus.

    None pour une productrice si un prix ou une commission manque pour une de ses ventes."""
    prod, ps = F.lire(run, F.PRODUITS), F.lire(run, F.PRIX_SEMAINE)
    if ap is None or ap.empty or not _ok(prod, "produit_id", "prix_catalogue_dt_kg") \
            or not _ok(ps, "type_prix", "semaine", "element_id", "valeur"):
        return {}
    prix = dict(zip(prod["produit_id"], prod["prix_catalogue_dt_kg"]))
    com = ps[ps["type_prix"] == "commission"]
    com = {(int(r.semaine), r.element_id): float(r.valeur) for r in com.itertuples()}
    out: dict[str, float | None] = {}
    for r in ap.itertuples():
        pc, c = _num(prix.get(r.produit_id)), com.get((int(r.semaine), r.produit_id))
        if r.source_id in out and out[r.source_id] is None:
            continue
        if pc is None or c is None:
            out[r.source_id] = None
            continue
        out[r.source_id] = out.get(r.source_id, 0.0) + pc * (1 - c) * float(r.quantite_kg)
    return out


def kg_deplaces(run, ref) -> tuple[float, float] | None:
    """Kg vendus par une autre productrice que dans `ref` (par semaine et produit), et total vendu ; None si indisponible."""
    tab = [F.lire(r, F.AFFECTATIONS_M2) for r in (run, ref)]
    if not all(_ok(t, "source_type", "source_id", "semaine", "produit_id", "quantite_kg") for t in tab):
        return None
    a, b = (t[t["source_type"] == "productrice"].groupby(["semaine", "produit_id", "source_id"])["quantite_kg"].sum() for t in tab)
    return float(a.sub(b, fill_value=0).clip(lower=0).sum()), float(a.sum())


def alpha_par_produit(run) -> pd.DataFrame:
    k = kpi_par_element(run, "M2", "alpha")
    if k.empty:
        return k
    return k.pivot_table(index="element_id", columns="semaine", values="valeur", aggfunc="mean") \
        .rename_axis(index="produit", columns="semaine")


# --------------------------------------------------------------------------- prix
def prix_croises(run) -> dict[str, pd.DataFrame]:
    ps = F.lire(run, F.PRIX_SEMAINE)
    out = {}
    for tp, titre in (("frais", "Frais par zone (DT/commande)"), ("commission", "Commission par produit"),
                      ("remise", "Remise par produit")):
        if _ok(ps, "type_prix", "element_id", "semaine", "valeur"):
            d = ps[ps["type_prix"] == tp]
            out[titre] = d.pivot_table(index="element_id", columns="semaine", values="valeur", aggfunc="first") \
                if len(d) else pd.DataFrame()
        else:
            out[titre] = pd.DataFrame()
    return out


# --------------------------------------------------------------------------- comparaison de runs
INDICATEURS_CLES = [  # (module, indicateur, libellé, agrégat sur les semaines, une fois ?)
    ("M1", "cout_total_dt", "M1 coût total (DT)", "sum", True),
    ("M1", "nb_hubs", "M1 hubs ouverts", "sum", True),
    ("M2", "taux_service", "M2 taux de service", "mean", False),
    ("M2", "cout_estime_total", "M2 coût estimé (DT)", "sum", False),
    ("M3", "kg_deposes", "M3 kg déposés", "sum", False),
    ("M4", "cout_estime_total", "M4 coût estimé (DT)", "sum", False),
    ("M4", "kg_non_servis", "M4 kg non servis", "sum", False),
    ("M5", "cout_total_dt", "M5 coût total (DT)", "sum", False),
    ("M5", "km_total", "M5 km", "sum", False),
    ("M6", "recette_frais_prevue", "M6 recette de frais (DT)", "sum", False),
    ("M6", "recette_commission_prevue", "M6 recette de commission (DT)", "sum", False),
]


def comparaison(runs: list[Path]) -> pd.DataFrame:
    """KPI clés côte à côte : pour chaque run, dernière semaine et total (moyenne pour un taux)."""
    lignes = []
    for m, ind, lib, agg, once in INDICATEURS_CLES:
        row = {"indicateur": lib}
        for r in runs:
            nom = Path(r).name
            if once:
                v = kpi_valeur(r, m, ind)
                row[f"{nom} · dernière sem."] = fmt(v, dec=0 if v is None or float(v).is_integer() or abs(v) >= 10 else 2)
                row[f"{nom} · total"] = row[f"{nom} · dernière sem."]
                continue
            k = kpi_lignes(r, m, ind)
            if not _ok(k, "semaine"):
                row[f"{nom} · dernière sem."] = row[f"{nom} · total"] = INDISPONIBLE
                continue
            par_sem = k.assign(valeur=pd.to_numeric(k["valeur"], errors="coerce")).groupby("semaine")["valeur"].sum()
            der = par_sem.loc[par_sem.index.max()]
            tot = par_sem.mean() if agg == "mean" else par_sem.sum()
            pct = agg == "mean"
            row[f"{nom} · dernière sem."] = fmt(der, pct=pct, dec=0)
            row[f"{nom} · total"] = fmt(tot, pct=pct, dec=0) + (" (moy.)" if pct else "")
        lignes.append(row)
    return pd.DataFrame(lignes).set_index("indicateur")


# --------------------------------------------------------------------------- bilan d'un run
def bilan_hebdo(run) -> pd.DataFrame:
    """Calcul d'affichage, une ligne par semaine : où vont les kg commandés, et le coût réel.

    commande = commandes.csv ; m2, m4, m5 = kg de commandes non servis par module (dépôts-ventes exclus) ;
    livre = commande − m2 − m4 − m5 ; cout = canaux externes + coût réel des tournées (définition de la
    boucle M4 ↔ M5, sans pénalité). Vide si un fichier manque : rien n'est remplacé par 0."""
    noms = (F.COMMANDES, F.NON_SERVIS_M2, F.NON_SERVIS_M4, F.NON_SERVIS_M5, F.CANAUX_EXTERNES, F.COUT_REEL_POINTS)
    if not all(F.existe(run, n) for n in noms):
        return pd.DataFrame()
    cmd, n2, n4, n5, ce, cr = (F.lire(run, n) for n in noms)

    def par_semaine(df, col, ids=None):
        if not _ok(df, "semaine", col):
            return pd.Series(dtype=float)
        if ids:
            df = df[~df[ids].astype(str).str.startswith("DEPOT-")]
        return pd.to_numeric(df[col], errors="coerce").groupby(df["semaine"].astype(int)).sum()

    b = pd.DataFrame({"commande": par_semaine(cmd, "quantite_kg")})
    for k, (df, col, ids) in {"m2": (n2, "kg_non_servis", "commande_id"), "m4": (n4, "kg_non_servis", "commande_id"),
                              "m5": (n5, "quantite_kg", "commande_ids")}.items():
        b[k] = par_semaine(df, col, ids).reindex(b.index).fillna(0.0)
    b["livre"] = (b["commande"] - b["m2"] - b["m4"] - b["m5"]).clip(lower=0)
    b["service"] = b["livre"] / b["commande"]
    b["accepte"] = 1 - b["m2"] / b["commande"]
    b["cout"] = par_semaine(ce, "cout_dt").add(par_semaine(cr, "cout_detour_dt"), fill_value=0).reindex(b.index)
    b["cout_kg"] = (b["cout"] / b["livre"]).where(b["livre"] > 0)
    b.index.name = "semaine"
    return b


def bilan(run) -> dict:
    """Totaux de bilan_hebdo sur les semaines du run ; {} si indisponible."""
    b = bilan_hebdo(run)
    if b.empty:
        return {}
    s = b[["commande", "m2", "m4", "m5", "livre", "cout"]].sum()
    return {**s.to_dict(), "service": s["livre"] / s["commande"] if s["commande"] else None,
            "cout_kg": s["cout"] / s["livre"] if s["livre"] else None, "perdu": s["commande"] - s["livre"]}
