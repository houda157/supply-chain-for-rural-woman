"""Page Carte : carte de décision (3/4) et panneau d'inspection (1/4)."""
import html

import streamlit as st
from streamlit_folium import st_folium

import carte
import fichiers as F
import indicateurs as I

ctx = st.session_state.get("ctx", {})
run, semaine, jour, scenario = ctx.get("run"), ctx.get("semaine"), ctx.get("jour"), ctx.get("scenario", "S0")

st.title("Carte de décision")
if run is None:
    st.info("Aucun run à afficher. Lancez un scénario depuis la page Scénarios.")
    st.stop()
for nom in (F.POINTS, F.HUBS):
    if not F.existe(run, nom):
        st.error(f"Fichier {nom} absent du run {run.name} : la carte ne peut pas être dessinée.")
        st.stop()
if semaine is None or jour is None:
    st.warning("Semaine ou jour indisponible dans ce run : les couches hebdomadaires restent vides.")

st.caption(f"Run **{run.name}** · semaine **{semaine if semaine is not None else I.INDISPONIBLE}** · "
           f"jour **{jour if jour is not None else I.INDISPONIBLE}** · scénario M1 **{scenario}**")


def puce(texte: str, couleur: str) -> str:
    return f"<span class='puce' style='background:{couleur}1f;color:{couleur};border-color:{couleur}'>{html.escape(texte)}</span>"


def metriques(items):
    for i in range(0, len(items), 2):
        cols = st.columns(2)
        for c, (lab, val) in zip(cols, items[i:i + 2]):
            c.metric(lab, val)


def source(texte: str):
    st.markdown(f"<div class='source'>Source : {html.escape(texte)}</div>", unsafe_allow_html=True)


def tableau(df, vide="aucune"):
    if df is None or df.empty:
        st.caption(vide)
    else:
        st.dataframe(df, hide_index=True, width="stretch")


def panneau(cible):
    noms = I.noms_points(run)
    if cible is None:
        r = I.resume_run(run, semaine)
        st.markdown(puce("RÉSUMÉ DU RUN", I.ACCENT), unsafe_allow_html=True)
        st.subheader(run.name)
        metriques([("Hubs ouverts", I.fmt(r["nb_hubs"], dec=0)), ("Coût M1", I.fmt(r["cout_m1"], "DT", dec=0)),
                   (f"Taux de service (sem. {semaine})", I.fmt(r["taux_service"], pct=True))])
        st.caption("Cliquez sur un hub, un site, une productrice ou un client pour l'inspecter.")
        source("M1 · kpi_M1.csv / M2 · kpi_M2.csv")
        return
    tp, pid = cible
    if tp == "hub":
        d = I.inspecter_hub(run, pid, semaine, jour)
        st.markdown(puce("HUB OUVERT", I.EMERAUDE), unsafe_allow_html=True)
        st.subheader(f"{pid} · {noms.get(pid, '')}")
        st.caption(f"Option : {d['option'] or I.INDISPONIBLE}")
        metriques([("Capacité de traitement", I.fmt(d["capacite_traitement"], "kg/sem.", dec=0)),
                   ("Utilisation traitement", I.fmt(d["util_traitement"], pct=True)),
                   ("Utilisation flotte", I.fmt(d["util_flotte"], pct=True)),
                   ("Productrices rattachées", I.fmt(d["nb_productrices"], dec=0)),
                   (f"Stock (début sem. {semaine + 1})", I.fmt(d["stock"], "kg"))])
        st.markdown(f"**Tournées du jour {jour}**")
        tableau(d["tournees"], "aucune tournée ce jour-là")
        st.markdown("**Prix d'ombre (DT/kg)**")
        tableau(d["prix_ombre"], I.INDISPONIBLE)
        st.markdown(f"**Coût estimé de collecte** : {I.fmt(d['cout_collecte_kg'], 'DT/kg', dec=3)}")
        source("M1 · hubs.csv, kpi_M1.csv / M3 · stock_hubs.csv / M4 · kpi_M4.csv, prix_ombre.csv / M5 · tournees.csv")
    elif tp == "site":
        st.markdown(puce("CANDIDAT NON RETENU", I.ARDOISE), unsafe_allow_html=True)
        st.subheader(f"{pid} · {noms.get(pid, '')}")
        opts = I.inspecter_site(run, pid)
        tableau(opts.rename(columns={"option_construction": "option", "capex_dt": "capex (DT)",
                                     "opex_fixe_dt_an": "opex (DT/an)", "capacite_stockage_kg": "stockage (kg)",
                                     "capacite_traitement_kg_semaine": "traitement (kg/sem.)"}), I.INDISPONIBLE)
        source("sites_hubs.csv (moins hubs.csv)")
    elif tp == "productrice":
        d = I.inspecter_productrice(run, pid, semaine)
        st.markdown(puce("PRODUCTRICE", I.couleurs_hubs(run).get(d["hub"], I.SANS_HUB)), unsafe_allow_html=True)
        st.subheader(f"{pid} · {noms.get(pid, '')}")
        metriques([("Hub", d["hub"] or I.INDISPONIBLE), ("kg vendus", I.fmt(d["kg_vendus"], "kg")),
                   ("kg déposés", I.fmt(d["kg_deposes"], "kg")),
                   ("Visites de collecte", I.fmt(d["visites"], dec=0))])
        st.markdown("**Non-service**")
        tableau(d["non_servi"], "aucun")
        source("M1 · affectation_productrices.csv / M2 · affectations_M2.csv / M3 · transferts_M3.csv / "
               "M5 · tournees.csv / M4, M5 · non_servis")
    elif tp == "client":
        d = I.inspecter_client(run, pid, semaine)
        st.markdown(puce("CLIENT", I.couleurs_hubs(run).get(d["hub"], I.SANS_HUB)), unsafe_allow_html=True)
        st.subheader(f"{pid} · {noms.get(pid, '')}")
        cmd = d["commandes"]
        metriques([("Zone", d["zone"] or I.INDISPONIBLE), ("Hub", d["hub"] or I.INDISPONIBLE),
                   ("Commandes", I.fmt(len(cmd) if F.existe(run, F.COMMANDES) else None, dec=0)),
                   ("kg livrés", I.fmt(d["kg_livres"], "kg"))])
        st.markdown(f"**Mode de livraison** : {', '.join(d['modes']) if d['modes'] else I.INDISPONIBLE}")
        cols = [c for c in ("commande_id", "produit_id", "quantite_kg", "jour_commande", "delai_max_jours") if c in cmd]
        tableau(cmd[cols] if len(cmd) else cmd, "aucune commande cette semaine")
        st.markdown("**Non-service**")
        tableau(d["non_servi"], "aucun")
        source("commandes.csv / M1 · affectation_zones.csv / M4 · points_M4.csv, canaux_externes.csv / "
               "M5 · cout_reel_points.csv")


gauche, droite = st.columns([3, 1], gap="medium")
with gauche:
    m = carte.construire_en_cache(str(run), F.signature(run), semaine if semaine is not None else -1,
                                  jour if jour is not None else -1, scenario)
    retour = st_folium(m, height=700, use_container_width=True, key=f"carte_{run.name}",
                       returned_objects=["last_object_clicked", "last_object_clicked_tooltip"])
with droite:
    with st.container(border=True):
        panneau(carte.identifier(run, retour) if semaine is not None else None)
