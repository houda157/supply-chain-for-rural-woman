"""Carte de décision (Folium) : une fonction par couche, `construire` assemble le tout.

Chaque couche est un `folium.FeatureGroup` ; `fg.nb_objets` compte les objets métier dessinés
(un hub, un site, une tournée…) pour les tests. Les info-bulles commencent par le `point_id`
de l'objet : le panneau d'inspection le retrouve ainsi après un clic.
"""
from __future__ import annotations

import copy
import html
import json
import os
import re
from pathlib import Path

import folium
import pandas as pd
import streamlit as st
from branca.element import MacroElement, Template
from folium.plugins import PolyLineTextPath

import fichiers as F
import indicateurs as I

COUCHES = ["Hubs ouverts", "Sites candidats non retenus", "Productrices", "Clients", "Rattachements",
           "Tournées du jour", "Navettes et canaux externes", "Non servis", "Scénario de secours M1"]


# --------------------------------------------------------------------------- outils
def _e(x) -> str:
    return html.escape("" if x is None else str(x))


def _popup(titre: str, lignes: list[tuple[str, str]], largeur: int = 260) -> folium.Popup:
    corps = "".join(f"<tr><td style='color:#64748b;padding-right:8px'>{_e(k)}</td><td><b>{_e(v)}</b></td></tr>"
                    for k, v in lignes)
    return folium.Popup(f"<div style='font-family:sans-serif;font-size:12px'><b>{_e(titre)}</b>"
                        f"<table style='margin-top:4px'>{corps}</table></div>", max_width=largeur)


def _fg(nom: str, show: bool = True) -> folium.FeatureGroup:
    fg = folium.FeatureGroup(name=nom, show=show)
    fg.nb_objets = 0
    return fg


def _croix(xy, couleur: str, tooltip: str, popup=None, taille: int = 18) -> folium.Marker:
    icone = folium.DivIcon(html=f"<div style='color:{couleur};font:700 {taille}px/1 sans-serif;"
                                f"text-shadow:0 0 2px #fff,0 0 2px #fff'>✕</div>",
                           icon_size=(taille, taille), icon_anchor=(taille // 2, taille // 2))
    return folium.Marker(xy, icon=icone, tooltip=tooltip, popup=popup)


# --------------------------------------------------------------------------- couches
def couche_hubs(run) -> folium.FeatureGroup:
    fg = _fg("Hubs ouverts")
    for r in I.hubs_ouverts(run).itertuples():
        xy, tip = (r.lat, r.lon), f"{r.hub_id} · {r.nom} · hub ouvert"
        cats = ", ".join(c for c in ("frais", "seche", "fini") if getattr(r, f"accepte_{c}", 0) == 1) or I.INDISPONIBLE
        lignes_pop = [
            ("Option", r.option_construction),
            ("Stockage", I.fmt(r.capacite_stockage_kg, "kg", dec=0)),
            ("Traitement", I.fmt(r.capacite_traitement_kg_semaine, "kg/sem.", dec=0)),
            ("Catégories", cats)]
        pop = lambda: _popup(f"{r.hub_id} · {r.nom}", lignes_pop)  # noqa: E731 - un Popup par marqueur
        folium.CircleMarker(xy, radius=22, stroke=False, fill=True, fill_color=I.EMERAUDE, fill_opacity=0.25,
                            tooltip=tip, popup=pop()).add_to(fg)
        folium.CircleMarker(xy, radius=10, color="#ffffff", weight=2, fill=True, fill_color=I.EMERAUDE,
                            fill_opacity=1, tooltip=tip, popup=pop()).add_to(fg)
        folium.Marker(xy, tooltip=tip, icon=folium.DivIcon(
            html=(f"<div style='font:600 12px sans-serif;color:{I.TEXTE};background:#ffffffe6;border:1px solid "
                  f"{I.EMERAUDE};border-radius:4px;padding:1px 5px;white-space:nowrap;display:inline-block'>"
                  f"{_e(r.hub_id)} · {_e(r.option_construction)}</div>"),
            icon_size=(140, 20), icon_anchor=(-14, 28))).add_to(fg)
        fg.nb_objets += 1
    return fg


def couche_sites(run) -> folium.FeatureGroup:
    fg = _fg("Sites candidats non retenus")
    for s in I.sites_non_retenus(run):
        if s["xy"] is None:
            continue
        lignes = []
        for o in s["options"].itertuples():
            lignes += [(f"{o.option_construction} · capex", I.fmt(getattr(o, "capex_dt", None), "DT", dec=0)),
                       ("  opex fixe", I.fmt(getattr(o, "opex_fixe_dt_an", None), "DT/an", dec=0)),
                       ("  stockage / traitement",
                        f"{I.fmt(getattr(o, 'capacite_stockage_kg', None), dec=0)} kg / "
                        f"{I.fmt(getattr(o, 'capacite_traitement_kg_semaine', None), dec=0)} kg/sem.")]
        folium.CircleMarker(s["xy"], radius=13, color=I.ARDOISE, weight=2.5, fill=True, fill_color="#cbd5e1",
                            fill_opacity=0.35, tooltip=f"{s['hub_id']} · {s['nom']} · candidat non retenu",
                            popup=_popup(f"{s['hub_id']} · {s['nom']} (non retenu)", lignes, 320)).add_to(fg)
        folium.Marker(s["xy"], tooltip=f"{s['hub_id']} · {s['nom']} · candidat non retenu",
                      icon=folium.DivIcon(
                          html=f"<div style='font:600 11px sans-serif;color:{I.ARDOISE};background:#ffffffe6;"
                               f"border:1px solid #94a3b8;border-radius:3px;padding:0 3px;white-space:nowrap'>"
                               f"{_e(s['hub_id'])}</div>",
                          icon_size=(44, 16), icon_anchor=(-10, 22))).add_to(fg)
        fg.nb_objets += 1
    return fg


def couche_productrices(run, semaine: int, couleurs: dict) -> folium.FeatureGroup:
    fg = _fg("Productrices")
    df = I.productrices(run, semaine)
    for r in (df.dropna(subset=["lat", "lon"]) if len(df) else df).itertuples():
        c = couleurs.get(r.hub_id, I.SANS_HUB)
        pop = _popup(f"{r.point_id} · {r.nom}", [
            ("Zone de cueillette", r.zone_cueillette_id or I.INDISPONIBLE), ("Hub", r.hub_id or I.INDISPONIBLE),
            (f"kg vendus (sem. {semaine})", I.fmt(r.kg_vendus, "kg")),
            (f"kg déposés (sem. {semaine})", I.fmt(r.kg_deposes, "kg")),
            ("Accès", "4x4 seulement" if r.acces_4x4 else "camionnette")])
        folium.CircleMarker((r.lat, r.lon), radius=5.5, fill=True, fill_color=c, fill_opacity=0.95,
                            color=I.TEXTE if r.acces_4x4 else "#ffffff", weight=3 if r.acces_4x4 else 1,
                            tooltip=f"{r.point_id} · {r.nom}", popup=pop).add_to(fg)
        fg.nb_objets += 1
    return fg


def couche_clients(run, semaine: int, couleurs: dict) -> folium.FeatureGroup:
    fg = _fg("Clients")
    df = I.clients(run, semaine)
    for r in (df.dropna(subset=["lat", "lon"]) if len(df) else df).itertuples():
        c = couleurs.get(r.hub_id, I.SANS_HUB)
        tip = f"{r.point_id} · {r.nom} ({r.sous_type})"
        pop = _popup(f"{r.point_id} · {r.nom}", [("Type", r.sous_type), ("Zone", r.zone_id),
                                                  ("Hub de la zone", r.hub_id or I.INDISPONIBLE),
                                                  (f"kg livrés (sem. {semaine})", I.fmt(r.kg_livres, "kg"))])
        if r.sous_type in ("labo", "marche"):
            folium.Marker((r.lat, r.lon), tooltip=tip, popup=pop, icon=folium.DivIcon(
                html=f"<div style='width:12px;height:12px;background:{c};border:1.5px solid #fff;"
                     f"box-shadow:0 0 0 1px {I.TEXTE}66'></div>", icon_size=(12, 12), icon_anchor=(6, 6))).add_to(fg)
        else:
            folium.CircleMarker((r.lat, r.lon), radius=5, fill=True, fill_color=c, fill_opacity=0.95,
                                color="#ffffff", weight=1, tooltip=tip, popup=pop).add_to(fg)
        fg.nb_objets += 1
    return fg


def couche_rattachements(run, couleurs: dict) -> folium.FeatureGroup:
    fg = _fg("Rattachements")
    xy = I.coords(run)
    for pid, hub in I.hub_des_productrices(run).items():
        if pid in xy and hub in xy:
            folium.PolyLine([xy[pid], xy[hub]], color=couleurs.get(hub, I.SANS_HUB), weight=1.5, opacity=0.5).add_to(fg)
            fg.nb_objets += 1
    cl = I.clients(run, None)
    for r in cl.itertuples() if len(cl) else []:
        if r.point_id in xy and r.hub_id in xy:
            folium.PolyLine([xy[r.point_id], xy[r.hub_id]], color=couleurs.get(r.hub_id, I.SANS_HUB), weight=1.5,
                            opacity=0.5, dash_array="4 5").add_to(fg)
            fg.nb_objets += 1
    return fg


def couche_tournees(run, semaine: int, jour: int, couleurs: dict) -> folium.FeatureGroup:
    fg = _fg("Tournées du jour")
    routes = I.chemins(run)
    for t in I.tournees_jour(run, semaine, jour):
        pts = I.trace(t, run, routes)
        if len(pts) < 2:
            continue
        c = couleurs.get(t["hub_id"], I.SANS_HUB)
        tip = (f"Tournée {t['vehicule_id']} ({t['type_vehicule'] or '?'}) · {t['instance']} · hub {t['hub_id']} · "
               f"départ {I.heure(t['depart'])} · retour {I.heure(t['retour'])} · "
               f"charge max {I.fmt(t['charge_max'], 'kg')} · {t['nb_arrets']} arrêts")
        ligne = folium.PolyLine(pts, color=c, weight=3.5, opacity=0.9, tooltip=tip,
                                dash_array=None if t["instance"] == "livraison" else "8 6")
        ligne.add_to(fg)
        PolyLineTextPath(ligne, "      ►      ", repeat=True, offset=5,
                         attributes={"fill": c, "font-size": "12"}).add_to(fg)
        fg.nb_objets += 1
    return fg


def couche_flux_externes(run, semaine: int) -> folium.FeatureGroup:
    fg = _fg("Navettes et canaux externes")
    xy = I.coords(run)
    nav = I.navettes(run, semaine)
    if len(nav):
        for (orig, dest), g in nav.groupby(["hub_id", "point_id"]):
            if orig in xy and dest in xy:
                tarif = I.tarif_navette(run, semaine, orig, dest)
                tip = (f"Navette {orig} → {dest} · {I.fmt(g['quantite_kg'].sum(), 'kg')} · "
                       f"commandes {'; '.join(g['commande_ids'].astype(str))} · "
                       f"coût : tarif R2 {I.fmt(tarif, 'DT/kg', dec=3)}")
                folium.PolyLine([xy[orig], xy[dest]], color=I.NAVETTE, weight=6, opacity=0.75, tooltip=tip).add_to(fg)
                fg.nb_objets += 1
    ce = I.envois_canaux(run, semaine)
    if len(ce):
        for (hub, cli, canal), g in ce.groupby(["hub_id", "client_id", "canal_id"]):
            if hub in xy and cli in xy:
                tip = (f"Canal {canal} · {hub} → {cli} · commandes {', '.join(g['commande_id'])} · "
                       f"{I.fmt(g['quantite_kg'].sum(), 'kg')} · coût {I.fmt(g['cout_dt'].sum(), 'DT', dec=2)}")
                folium.PolyLine([xy[hub], xy[cli]], color=I.COULEURS_CANAUX.get(canal, I.ARDOISE), weight=2.5,
                                opacity=0.85, dash_array="2 6", tooltip=tip).add_to(fg)
                fg.nb_objets += 1
    return fg


def couche_non_servis(run, semaine: int) -> folium.FeatureGroup:
    fg = _fg("Non servis")
    xy, noms = I.coords(run), I.noms_points(run)
    for r in I.non_servis(run, semaine).itertuples():
        if r.point_id not in xy:
            continue
        pop = _popup(f"{r.point_id} · {noms.get(r.point_id, '')} · non servi", [
            ("Module", r.modules), ("Raison", r.raisons), ("kg", I.fmt(r.kg, "kg")),
            ("Commandes", r.commandes[:200])], 320)
        _croix(xy[r.point_id], I.ALERTE, f"{r.point_id} · non servi ({r.modules} : {r.raisons})", pop).add_to(fg)
        fg.nb_objets += 1
    return fg


def couche_secours(run, scenario: str) -> folium.FeatureGroup:
    fg = _fg("Scénario de secours M1", show=scenario != "S0")
    a = I.secours(run, scenario)
    if a.empty:
        return fg
    xy = I.coords(run)
    cl = I.clients(run, None)
    par_zone = cl.groupby("zone_id")["point_id"].apply(list).to_dict() if len(cl) else {}
    for r in a.itertuples():
        cibles = [r.element_id] if r.type_element == "productrice" else par_zone.get(r.element_id, [])
        for pid in cibles:
            if pid not in xy:
                continue
            if r.hub_id and r.hub_id in xy:
                folium.PolyLine([xy[pid], xy[r.hub_id]], color=I.SECOURS, weight=2.2, opacity=0.85,
                                dash_array=None if r.type_element == "productrice" else "4 5",
                                tooltip=f"Secours {scenario} : {pid} → {r.hub_id}").add_to(fg)
            else:
                etat = "non collectée" if r.type_element == "productrice" else "non servie"
                _croix(xy[pid], I.SECOURS, f"{pid} · {etat} en {scenario}", taille=16).add_to(fg)
            fg.nb_objets += 1
    return fg


# --------------------------------------------------------------------------- légende
class Legende(MacroElement):
    """Bloc HTML fixe en bas à droite, injecté comme contrôle Leaflet (rendu aussi par st_folium)."""
    _template = Template("""
        {% macro script(this, kwargs) %}
        var legende_{{ this.get_name() }} = L.control({position: 'bottomright'});
        legende_{{ this.get_name() }}.onAdd = function (map) {
            var d = L.DomUtil.create('div', 'legende-projetro');
            d.innerHTML = {{ this.contenu_js }};
            L.DomEvent.disableClickPropagation(d);
            return d;
        };
        legende_{{ this.get_name() }}.addTo({{ this._parent.get_name() }});
        {% endmacro %}
    """)

    def __init__(self, contenu: str):
        super().__init__()
        self._name = "Legende"
        self.contenu_js = json.dumps(contenu)


def _legende_html(couleurs: dict, vol_oiseau: bool, scenario: str) -> str:
    def puce(style, label):
        return f"<div style='display:flex;align-items:center;gap:6px;margin:2px 0'>{style}<span>{label}</span></div>"
    rond = lambda c, b="#fff", w=1, s=10: (f"<span style='display:inline-block;width:{s}px;height:{s}px;border-radius:50%;"  # noqa: E731
                                           f"background:{c};border:{w}px solid {b}'></span>")
    trait = lambda c, dash=False, w=3: (f"<span style='display:inline-block;width:22px;border-top:{w}px "  # noqa: E731
                                        f"{'dashed' if dash else 'solid'} {c}'></span>")
    lignes = [
        puce(f"<span style='display:inline-block;width:14px;height:14px;border-radius:50%;background:{I.EMERAUDE};"
             f"box-shadow:0 0 0 5px {I.EMERAUDE}40'></span>", "Hub ouvert"),
        puce(rond("transparent", I.ARDOISE, 2, 12), "Site candidat non retenu"),
        puce(rond("#94a3b8"), "Productrice (couleur du hub)"),
        puce(rond("#94a3b8", I.TEXTE, 3), "Productrice accessible en 4x4 seulement"),
        puce("<span style='display:inline-block;width:10px;height:10px;background:#94a3b8'></span>", "Client labo / marché"),
        puce(rond("#94a3b8"), "Client particulier"),
        puce(trait("#475569"), "Tournée de livraison"),
        puce(trait("#475569", True), "Tournée de collecte (► sens)"),
        puce(trait(I.NAVETTE, w=5), "Navette entre hubs"),
        *[puce(trait(c, True, 2), f"Canal {k}") for k, c in I.COULEURS_CANAUX.items()],
        puce(f"<span style='color:{I.ALERTE};font-weight:700'>✕</span>", "Non servi"),
    ]
    if scenario != "S0":
        lignes.append(puce(trait(I.SECOURS), f"Secours M1 ({scenario})"))
    hubs = "".join(f"<span style='display:inline-flex;align-items:center;gap:3px;margin-right:8px'>"
                   f"{rond(c)}{_e(h)}</span>" for h, c in couleurs.items())
    note = ("<div style='margin-top:4px;color:#d97706'>Tracé à vol d'oiseau (pas de chemins.json)</div>"
            if vol_oiseau else "")
    return (f"<div style='background:#fff;border:1px solid {I.LIGNE};border-radius:8px;padding:8px 10px;"
            f"font:12px sans-serif;color:{I.TEXTE};box-shadow:0 1px 4px #0002;max-width:240px'>"
            f"<b>Légende</b>{''.join(lignes)}<div style='margin-top:4px'><b>Hubs</b><br>{hubs}</div>{note}</div>")


# --------------------------------------------------------------------------- assemblage
def cle_carto() -> str | None:
    """Clé CARTO : variable d'environnement CARTO_API_KEY, sinon .streamlit/secrets.toml (non versionné)."""
    cle = os.environ.get("CARTO_API_KEY")
    if not cle:
        try:
            cle = st.secrets.get("CARTO_API_KEY")
        except Exception:  # noqa: BLE001 - pas de fichier de secrets : fond sans clé
            cle = None
    return cle or None


def _carte_vide(run) -> folium.Map:
    m = folium.Map(tiles=None, control_scale=True)
    # CartoDB positron demande une clé depuis septembre 2026 (sinon tuiles « API KEY REQUIRED ») :
    # avec CARTO_API_KEY, positron par défaut ; sans clé, fond clair Esri. OpenStreetMap en option.
    cle = cle_carto()
    if cle:
        folium.TileLayer(f"https://{{s}}.basemaps.cartocdn.com/light_all/{{z}}/{{x}}/{{y}}.png?key={cle}",
                         name="CartoDB positron", attr="&copy; OpenStreetMap contributors &copy; CARTO",
                         subdomains="abcd", max_zoom=19).add_to(m)
    else:
        folium.TileLayer("https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Light_Gray_Base/"
                         "MapServer/tile/{z}/{y}/{x}", name="Fond clair (Esri)", attr="Tiles &copy; Esri",
                         max_zoom=16).add_to(m)
    folium.TileLayer("OpenStreetMap", name="OpenStreetMap", show=False).add_to(m)
    xy = list(I.coords(run).values())
    if xy:
        lat, lon = [p[0] for p in xy], [p[1] for p in xy]
        m.fit_bounds([[min(lat), min(lon)], [max(lat), max(lon)]], padding=(20, 20))
    else:
        m.location, m.zoom_start = [36.5, 9.0], 8
    return m


def construire(run, semaine: int, jour: int, scenario: str = "S0") -> folium.Map:
    """Carte complète du run pour (semaine, jour, scénario M1). `m.couches` : {nom: FeatureGroup}."""
    m = _carte_vide(run)
    couleurs = I.couleurs_hubs(run)
    couches = [
        couche_rattachements(run, couleurs),
        couche_secours(run, scenario),
        couche_flux_externes(run, semaine),
        couche_tournees(run, semaine, jour, couleurs),
        couche_sites(run),
        couche_productrices(run, semaine, couleurs),
        couche_clients(run, semaine, couleurs),
        couche_hubs(run),
        couche_non_servis(run, semaine),
    ]
    for fg in couches:
        fg.add_to(m)
    m.couches = {fg.layer_name: fg for fg in couches}
    folium.LayerControl(collapsed=True, position="topright").add_to(m)
    Legende(_legende_html(couleurs, I.chemins(run) is None, scenario)).add_to(m)
    return m


@st.cache_resource(show_spinner="Construction de la carte…", max_entries=24)
def _construire_cache(run: str, signature: tuple, semaine: int, jour: int, scenario: str) -> folium.Map:
    return construire(Path(run), semaine, jour, scenario)


def construire_en_cache(run: str, signature: tuple, semaine: int, jour: int, scenario: str) -> folium.Map:
    """Reconstruite seulement si le run (ou un de ses fichiers), la semaine, le jour ou le scénario change.

    Renvoie une copie : st_folium renomme les variables des couches dans l'objet qu'il reçoit, et un
    objet en cache affiché une deuxième fois référencerait des couches inexistantes (carte vide)."""
    return copy.deepcopy(_construire_cache(run, signature, semaine, jour, scenario))


def mini_carte(run) -> folium.Map:
    """Hubs ouverts et sites non retenus seulement (page Scénarios)."""
    m = _carte_vide(run)
    couche_sites(run).add_to(m)
    couche_hubs(run).add_to(m)
    return m


# --------------------------------------------------------------------------- clic -> objet
_ID = re.compile(r"^\s*([A-Z]+\d+)\b")


def identifier(run, retour: dict | None) -> tuple[str, str] | None:
    """(type, point_id) de l'objet cliqué : 'hub', 'site', 'productrice' ou 'client'."""
    if not retour:
        return None
    pid = None
    tip = retour.get("last_object_clicked_tooltip")
    if tip:
        m = _ID.match(str(tip))
        pid = m.group(1) if m else None
    if pid is None and retour.get("last_object_clicked"):
        c = retour["last_object_clicked"]
        lat, lon = c.get("lat"), c.get("lng")
        if lat is not None and lon is not None:
            for k, (a, b) in I.coords(run).items():
                if abs(a - lat) < 1e-5 and abs(b - lon) < 1e-5:
                    pid = k
                    break
    if pid is None:
        return None
    p = F.lire(run, F.POINTS)
    if p.empty or not (p["point_id"] == pid).any():
        return None
    tp = p.loc[p["point_id"] == pid, "type_point"].iloc[0]
    if tp == "hub":
        h = F.lire(run, F.HUBS)
        tp = "hub" if not h.empty and (h["hub_id"] == pid).any() else "site"
    return tp, pid
