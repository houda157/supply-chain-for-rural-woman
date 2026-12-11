"""Carte de décision : prépare les données du composant MapLibre `composant_carte/` et les vignettes SVG.

Le composant reçoit tous les runs d'un coup : changer de scénario, de semaine ou de jour ne recharge
pas la carte et garde le cadrage. Une valeur absente vaut None (« indisponible » à l'écran), jamais 0.
"""
from __future__ import annotations

import base64
import html
import json
import math
from pathlib import Path

import pandas as pd
import streamlit as st
import streamlit.components.v1 as components

import fichiers as F
import indicateurs as I
import scenarios_meta as SM

ICI = Path(__file__).resolve().parent
TRACES = sorted((ICI / "donnees").glob("chemins_osm*.json"))  # un fichier par région
# La couleur suit le site, quel que soit le scénario (trois premières : distinctes pour les daltoniens).
COULEURS_SITES = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#6a4ce2"]


# --------------------------------------------------------------------------- tracés routiers
@st.cache_data(show_spinner=False)
def _traces(chemin: str, mtime: float) -> dict:
    return json.loads(Path(chemin).read_text(encoding="utf-8"))


def traces(run) -> dict:
    """{'A>B': [polyline, km]} si les tracés OSM ont été calculés pour les mêmes points que le run, sinon {}."""
    xy = I.coords(run)
    for f in TRACES if xy else []:
        d = _traces(str(f), f.stat().st_mtime)
        if all(k in d["points"] and max(abs(a - b) for a, b in zip(v, d["points"][k])) <= 1e-4 for k, v in xy.items()):
            return d["routes"]
    return {}


def source_traces() -> str:
    return _traces(str(TRACES[0]), TRACES[0].stat().st_mtime)["source"] if TRACES else ""


def decoder(s: str) -> list[tuple[float, float]]:
    out, i, cur = [], 0, [0, 0]
    while i < len(s):
        for k in (0, 1):
            r = dec = 0
            while True:
                c = ord(s[i]) - 63
                i += 1
                r |= (c & 0x1F) << dec
                dec += 5
                if c < 0x20:
                    break
            cur[k] += ~(r >> 1) if r & 1 else r >> 1
        out.append((cur[0] / 1e5, cur[1] / 1e5))
    return out


def couleurs_sites(run) -> dict[str, str]:
    s = F.lire(run, F.SITES_HUBS)
    ids = sorted(s["hub_id"].unique()) if "hub_id" in s else sorted(I.couleurs_hubs(run))
    return {h: COULEURS_SITES[i % len(COULEURS_SITES)] for i, h in enumerate(ids)}


# --------------------------------------------------------------------------- données du composant
def _net(v):
    """Valeur transmissible en JSON : NaN et NA deviennent None."""
    if isinstance(v, dict):
        return {str(k): _net(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [_net(x) for x in v]
    if v is None or v is pd.NA:
        return None
    if hasattr(v, "item"):
        v = v.item()
    if isinstance(v, float):
        return None if math.isnan(v) else round(v, 4)
    return v


def _lignes(df: pd.DataFrame, cols: list[str]) -> list[dict]:
    cols = [c for c in cols if c in df.columns]
    return df[cols].to_dict("records") if len(df) else []


def _non_livres(run, t: int) -> list[dict]:
    """Points avec des kg non livrés : M4 et M5 (I.non_servis), plus les commandes que M2 a refusées."""
    L = _lignes(I.non_servis(run, t), ["point_id", "modules", "raisons", "kg"])
    n2 = F.lire(run, F.NON_SERVIS_M2, t)
    if len(n2):
        n2 = n2.assign(point_id=n2["commande_id"].map(I.client_des_commandes(run))).dropna(subset=["point_id"])
        L += [{"point_id": k, "modules": "M2", "raisons": "offre", "kg": v}
              for k, v in n2.groupby("point_id")["kg_non_servis"].sum().items() if v > 1e-6]
    return L


def donnees_semaine(run, t: int) -> dict:
    hubs = list(I.couleurs_hubs(run))
    tours = []
    tn = F.lire(run, F.TOURNEES, t)
    for j in sorted(tn["jour"].dropna().unique()) if "jour" in tn else []:
        for x in I.tournees_jour(run, t, int(j)):
            g = tn[(tn["jour"] == j) & (tn["vehicule_id"] == x["vehicule_id"]) &
                   (tn["instance"] == x["instance"])].sort_values("rang")
            tours.append({"j": int(j), "v": x["vehicule_id"], "type": x["type_vehicule"], "inst": x["instance"],
                          "hub": x["hub_id"], "pts": x["points"], "h": list(g.get("heure_arrivee_min", [])),
                          "max": x["charge_max"], "n": x["nb_arrets"]})
    flux = []
    nav = I.navettes(run, t)
    for (o, d), g in nav.groupby(["hub_id", "point_id"]) if len(nav) else []:
        flux.append({"type": "NAVETTE", "o": o, "d": d, "kg": g["quantite_kg"].sum(), "cout": None, "n": len(g)})
    ce = I.envois_canaux(run, t)
    for (o, d, c), g in ce.groupby(["hub_id", "client_id", "canal_id"]) if len(ce) else []:
        flux.append({"type": c, "o": o, "d": d, "kg": g["quantite_kg"].sum(), "cout": g["cout_dt"].sum(), "n": len(g)})
    st_ = F.lire(run, F.STOCK_HUBS, t + 1)
    po = F.lire(run, F.PRIX_OMBRE, t)
    cmd = F.lire(run, F.COMMANDES, t)
    b = I.bilan_hebdo(run)
    return {
        "vendus": I.kg_vendus(run, t) if F.existe(run, F.AFFECTATIONS_M2) else None,
        "deposes": I.kg_deposes(run, t) if F.existe(run, F.TRANSFERTS_M3) else None,
        "livres": I.kg_livres_clients(run, t),
        "commandes": ({k: [len(g), g["quantite_kg"].sum()] for k, g in cmd.groupby("client_id")} if len(cmd) else None),
        "hubs": {h: {"traitement": I.kpi_valeur(run, "M4", "utilisation_traitement", t, h),
                     "flotte": I.kpi_valeur(run, "M4", "utilisation_flotte", t, h),
                     "stock": st_.loc[st_["hub_id"] == h, "kg"].sum() if len(st_) else None,
                     "ombre": _lignes(po[po["element_id"] == h] if len(po) else po, ["contrainte", "valeur_dt_kg"])}
                 for h in hubs},
        "tours": tours, "flux": flux,
        "ns": _non_livres(run, t),
        "bilan": b.loc[t].to_dict() if t in b.index else None,
    }


def donnees_run(run) -> dict:
    """Tout ce que la carte affiche d'un run."""
    run = Path(run)
    p, hubs_df = F.lire(run, F.POINTS), I.hubs_ouverts(run)
    acc, att, zh = I.acces_4x4_seulement(run), I.hub_des_productrices(run), I.hub_des_zones(run)
    ouverts = set(hubs_df["hub_id"]) if len(hubs_df) else set()
    xy, pts = I.coords(run), {}
    for r in p.itertuples() if len(p) else []:
        if r.point_id not in xy:
            continue
        tp = r.type_point if r.type_point != "hub" else ("hub" if r.point_id in ouverts else "site")
        pts[r.point_id] = {"t": tp, "nom": r.nom, "sous": r.sous_type, "xy": xy[r.point_id], "zone": r.zone_id,
                           "cueillette": r.zone_cueillette_id, "q4": r.point_id in acc,
                           "hub": att.get(r.point_id) if tp == "productrice" else zh.get(r.zone_id)
                           if tp == "client" else None}
    par_zone: dict[str, list] = {}
    for k, v in pts.items():
        if v["t"] == "client":
            par_zone.setdefault(v["zone"], []).append(k)
    secours = {}
    for s in I.scenarios_m1(run)[1:]:
        secours[s] = [[q, r.hub_id or None] for r in I.secours(run, s).itertuples()
                      for q in ([r.element_id] if r.type_element == "productrice" else par_zone.get(r.element_id, []))]
    inf = SM.infos(run.name)
    return _net({
        "id": run.name, "num": inf["num"], "titre": inf["titre"], "resume": inf["resume"], "region": bool(inf.get("autre_region")), "alerte": inf.get("alerte"),
        "changement": inf["changement"], "jours": I.jours_ouvres(run), "points": pts,
        "couleurs": couleurs_sites(run),
        "hubs": {r["hub_id"]: {**r, "cout_collecte": I.kpi_valeur(run, "M1", "cout_collecte_estime_kg", None, r["hub_id"])}
                 for r in _lignes(hubs_df, ["hub_id", "option_construction", "capacite_stockage_kg",
                                            "capacite_traitement_kg_semaine"])},
        "sites": {s["hub_id"]: _lignes(s["options"], list(s["options"].columns)) for s in I.sites_non_retenus(run)},
        "secours": secours, "sem": {t: donnees_semaine(run, t) for t in I.semaines(run)},
    })


@st.cache_data(show_spinner="Préparation de la carte…", max_entries=8)
def donnees_carte(noms: tuple[str, ...], signatures: tuple) -> dict:
    """Runs et tracés nécessaires ; `signatures` (dates des fichiers) sert de clé de cache."""
    runs, routes = [], {}
    for n in noms:
        d = donnees_run(n)
        tr, paires = traces(n), set()
        for s in d["sem"].values():
            for x in s["tours"]:
                paires |= {f"{a}>{b}" for a, b in zip(x["pts"], x["pts"][1:])}
            paires |= {f"{x['o']}>{x['d']}" for x in s["flux"]}
        for k, v in d["points"].items():
            if v["hub"]:
                paires.add(f"{k}>{v['hub']}")
        d["routier"] = bool(tr)
        prefixe = d["tr"] = "r:" if d["region"] else ""
        routes.update({prefixe + k: tr[k][0] for k in paires if k in tr})
        runs.append(d)
    return {"runs": runs, "routes": routes, "source_routes": source_traces(), "reference": SM.REFERENCE}


_composant = components.declare_component("carte_decision", path=str(ICI / "composant_carte"))


def afficher(runs: list[Path], run: Path, semaine: int | None, sur_changement=None) -> None:
    noms = tuple(str(r) for r in runs)
    d = donnees_carte(noms, tuple(F.signature(r) for r in runs))
    _composant(donnees=d, run=run.name, semaine=semaine, key="carte", on_change=sur_changement)


# --------------------------------------------------------------------------- vignettes
@st.cache_data(show_spinner=False)
def _police() -> str:
    """Figtree gras réduite aux lettres utiles : une image SVG ne peut pas charger la police de la page."""
    return base64.b64encode((ICI / "static" / "figtree-vignette.woff2").read_bytes()).decode()


@st.cache_data(show_spinner=False, max_entries=32)
def vignette(run: str, signature: tuple, semaine: int, largeur: int = 440, hauteur: int = 250) -> str:
    """Petit plan SVG du run : tournées de la semaine sur les routes, hubs, points et clients non servis."""
    d = donnees_run(run)
    s = d["sem"].get(str(semaine)) or next(iter(d["sem"].values()), None)
    if not d["points"] or s is None:
        return ""
    xs = [v["xy"][1] for v in d["points"].values()]
    ys = [v["xy"][0] for v in d["points"].values()]
    kx = math.cos(math.radians(sum(ys) / len(ys)))
    ech = min((largeur - 40) / ((max(xs) - min(xs)) * kx), (hauteur - 40) / (max(ys) - min(ys)))
    ox = (largeur - (max(xs) - min(xs)) * kx * ech) / 2
    oy = (hauteur - (max(ys) - min(ys)) * ech) / 2

    def px(la, lo):
        return round(ox + (lo - min(xs)) * kx * ech, 1), round(oy + (max(ys) - la) * ech, 1)

    tr, deja, traits = traces(run), set(), []
    for x in s["tours"]:
        for a, b in zip(x["pts"], x["pts"][1:]):
            if (cle := (min(a, b), max(a, b), x["hub"])) in deja:
                continue
            deja.add(cle)
            co = decoder(tr[f"{a}>{b}"][0]) if f"{a}>{b}" in tr else [d["points"][a]["xy"], d["points"][b]["xy"]]
            pts = [px(*co[0])]
            for c in co[1:]:
                q = px(*c)
                if abs(q[0] - pts[-1][0]) + abs(q[1] - pts[-1][1]) > 2.5:
                    pts.append(q)
            pts.append(px(*co[-1]))
            traits.append(f"<path d='M{' '.join(f'{u},{w}' for u, w in pts)}' stroke='{d['couleurs'].get(x['hub'])}' "
                          "fill='none' stroke-width='2' stroke-opacity='.75' stroke-linejoin='round'/>")
    ronds, dessus = [], []
    ns = {r["point_id"] for r in s["ns"] if r["modules"] != "M2"}  # les refus de M2 touchent presque tous les clients
    for k, v in d["points"].items():
        u, w = px(*v["xy"])
        c = d["couleurs"].get(v["hub"], "#8f8496")
        if v["t"] == "hub":
            dessus.append(f"<rect x='{u - 7}' y='{w - 7}' width='14' height='14' fill='{d['couleurs'][k]}' stroke='#fff' "
                          f"stroke-width='2' transform='rotate(45 {u} {w})'/><text x='{u + 13}' y='{w + 4}' font-size='13' "
                          f"font-weight='700' fill='#2a1533' stroke='#f5f0f7' stroke-width='3' paint-order='stroke' "
                          f"font-family='Figtree,sans-serif'>{html.escape(v['nom'].split(' (')[0])}</text>")
        elif v["t"] == "site":
            ronds.append(f"<rect x='{u - 5}' y='{w - 5}' width='10' height='10' fill='#f5f0f7' stroke='#8f8496' "
                         f"stroke-width='1.5' transform='rotate(45 {u} {w})'/>")
        elif v["t"] == "productrice":
            ronds.append(f"<circle cx='{u}' cy='{w}' r='3.6' fill='{c}' stroke='#fff'/>")
        else:
            ronds.append(f"<rect x='{u - 3}' y='{w - 3}' width='6' height='6' fill='{c}' stroke='#fff' stroke-width='.8'/>")
        if k in ns:
            dessus.append(f"<path d='M{u - 5},{w - 5}l10,10m0,-10l-10,10' stroke='#fff' stroke-width='5'/>"
                          f"<path d='M{u - 5},{w - 5}l10,10m0,-10l-10,10' stroke='#b42318' stroke-width='2.5'/>")
    alt = html.escape(f"Plan du scénario {d['titre']}, semaine {semaine}")
    svg = (f"<svg viewBox='0 0 {largeur} {hauteur}' role='img' aria-label=\"{alt}\" xmlns='http://www.w3.org/2000/svg'>"
            f"<style>@font-face{{font-family:Figtree;src:url(data:font/woff2;base64,{_police()})}}</style>"
            f"{''.join(traits + ronds + dessus)}</svg>")
    # st.html retire les balises svg : on passe par une image.
    return f"<img alt=\"{alt}\" src='data:image/svg+xml;base64,{base64.b64encode(svg.encode()).decode()}'>"
