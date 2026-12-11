"""Graphiques Altair de l'interface : un style commun, info-bulles en français."""
from __future__ import annotations

import altair as alt
import pandas as pd
import streamlit as st

ACCENT, GRIS, ENCRE = "#6a2c70", "#8f8496", "#2a1533"
PERTES = {"livre": ("Livré", "#6a2c70"), "m2": ("Refusé faute d'offre (M2)", "#f2a600"),
          "m4": ("Bloqué au transport (M4)", "#c4372b"), "m5": ("Raté en tournée (M5)", "#2f7fd0")}
MODES = {"flotte": "Camions", "POSTE": "La Poste", "TRANSP": "Transporteur", "LOUAGE": "Louage", "navette": "Navette"}
_ESP = "replace(replace(format(datum.value, ',.0f'), ',', ' '), ',', ' ')"


def fr(v, dec: int = 0) -> str:
    return f"{v:,.{dec}f}".replace(",", " ").replace(".", ",")


def montrer(c: alt.Chart, hauteur: int = 260) -> None:
    st.altair_chart(
        c.properties(height=hauteur).configure(font="Figtree, sans-serif", background="transparent")
        .configure_view(stroke=None)
        .configure_axis(labelColor="#655770", titleColor="#655770", labelFontSize=12, titleFontSize=12, titleFontWeight="normal",
                        gridColor="#ece6ef", domainColor="#c3b8c8", tickColor="#c3b8c8", labelAngle=0)
        .configure_legend(labelColor=ENCRE, labelFontSize=12, title=None, orient="top", labelLimit=260, symbolType="square")
        .configure_header(labelFontSize=13, labelFontWeight=600, labelColor=ENCRE, title=None),
        width="stretch", theme=None)


def devenir(bilans: dict[str, pd.DataFrame]) -> alt.Chart:
    """Kg commandés par semaine, répartis entre livré et pertes ; une colonne de barres par run."""
    L = []
    for nom, b in bilans.items():
        for t, r in b.iterrows():
            for i, (k, (lib, _)) in enumerate(PERTES.items()):
                L.append({"run": nom, "semaine": f"S{t}", "quoi": lib, "ordre": i, "kg": r[k],
                          "texte": f"{fr(r[k])} kg ({fr(100 * r[k] / r['commande'])} %)"})
    d = pd.DataFrame(L)
    util = [v for v in PERTES.values() if d.loc[d["quoi"] == v[0], "kg"].sum() > 0.5]
    return alt.Chart(d[d["kg"] > 0]).mark_bar(size=34, stroke="#fff", strokeWidth=1.5).encode(
        x=alt.X("run:N", title=None, sort=list(bilans), axis=alt.Axis(labelLimit=150, labelAngle=0)),
        y=alt.Y("kg:Q", title="kg commandés", axis=alt.Axis(labelExpr=_ESP, tickCount=5)),
        color=alt.Color("quoi:N", scale=alt.Scale(domain=[v[0] for v in util], range=[v[1] for v in util])),
        order=alt.Order("ordre:Q"), column=alt.Column("semaine:N", spacing=26),
        tooltip=[alt.Tooltip("run:N", title="Scénario"), alt.Tooltip("semaine:N", title="Semaine"),
                 alt.Tooltip("quoi:N", title=" "), alt.Tooltip("texte:N", title="Quantité")])


def courbes(series: dict[str, pd.Series], unite: str, pct: bool = False, couleurs: list[str] | None = None) -> alt.Chart:
    """Courbes par semaine ; la première série est mise en avant, les autres sont en gris pointillé."""
    noms = list(series)
    d = pd.DataFrame([{"serie": n, "semaine": f"S{t}", "v": v, "texte": f"{fr(100 * v)} %" if pct else f"{fr(v, 2 if abs(v) < 100 else 0)} {unite}"}
                      for n, s in series.items() for t, v in s.dropna().items()])
    coul = alt.Scale(domain=noms, range=couleurs or [ACCENT, "#6b5f72", "#f47230"][:len(noms)])
    base = alt.Chart(d).encode(
        x=alt.X("semaine:N", title=None, scale=alt.Scale(padding=.35)),
        y=alt.Y("v:Q", title=None if pct else unite, axis=alt.Axis(format="%", tickCount=4) if pct else alt.Axis(labelExpr="replace(replace(format(datum.value, ',.2~f'), ',', ' '), '.', ',')", tickCount=4),
                scale=alt.Scale(domain=[0, 1]) if pct else alt.Scale(zero=True, domainMax=max(d["v"].max() * 1.15, 1e-6))),
        color=alt.Color("serie:N", scale=coul, legend=alt.Legend(symbolType="stroke", symbolStrokeWidth=3) if len(noms) > 1 else None),
        tooltip=[alt.Tooltip("serie:N", title=" "), alt.Tooltip("semaine:N", title="Semaine"), alt.Tooltip("texte:N", title="Valeur")])
    traits = base.mark_line(strokeWidth=2.5).encode(
        strokeDash=alt.StrokeDash("serie:N", legend=None, scale=alt.Scale(domain=noms, range=[[1, 0]] * len(noms) if couleurs else [[1, 0], [5, 4], [1, 0]][:len(noms)])))
    textes = base.transform_filter(alt.datum.serie == noms[0]).mark_text(dy=-14, fontWeight=600, fontSize=12.5).encode(
        text="texte:N", color=alt.value(ENCRE))
    if couleurs:  # entités comparables : pas de série mise en avant, la légende et l'info-bulle suffisent
        return traits + base.mark_point(size=75, filled=True, opacity=1)
    return traits + base.mark_point(size=75, filled=True, opacity=1) + textes


def barres(d: pd.DataFrame, x: str, y: str, unite: str, dec: int = 0, couleur: str = ACCENT) -> alt.Chart:
    d = d.assign(texte=d[y].map(lambda v: f"{fr(v, dec)} {unite}"))
    b = alt.Chart(d).encode(x=alt.X(f"{x}:N", title=None, sort=None), y=alt.Y(f"{y}:Q", title=unite, axis=alt.Axis(tickCount=4, labelExpr=_ESP)),
                            tooltip=[alt.Tooltip(f"{x}:N", title=" "), alt.Tooltip("texte:N", title="Valeur")])
    c = b.mark_bar(size=28, color=couleur, cornerRadiusEnd=3)
    return c + b.mark_text(dy=-8, color=ENCRE, fontSize=12).encode(text="texte:N") if len(d) <= 8 else c


def modes(k: pd.DataFrame) -> alt.Chart:
    """k : semaine, element_id, valeur (kpi_M4, kg_par_mode)."""
    ordre = [m for m in MODES if k.loc[k["element_id"] == m, "valeur"].sum() > 0]
    d = k[k["element_id"].isin(ordre)].assign(mode=lambda x: x["element_id"].map(MODES), sem=lambda x: "S" + x["semaine"].astype(str),
                                             texte=lambda x: x["valeur"].map(lambda v: fr(v) + " kg"))
    return alt.Chart(d).mark_bar(size=14, cornerRadiusEnd=3, color=ACCENT).encode(
        y=alt.Y("mode:N", title=None, sort=[MODES[m] for m in ordre]), x=alt.X("valeur:Q", title="kg transportés", axis=alt.Axis(labelExpr=_ESP, tickCount=2)),
        column=alt.Column("sem:N", spacing=24), tooltip=[alt.Tooltip("mode:N", title="Mode"), alt.Tooltip("texte:N", title="Quantité")]).properties(width=125)
