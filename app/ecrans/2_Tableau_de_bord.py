"""Page Tableau de bord : KPI de chaque module pour la semaine choisie, courbes, prix d'ombre."""
import streamlit as st

import carte
import fichiers as F
import graphes as G
import indicateurs as I
import scenarios_meta as SM

ctx = st.session_state.get("ctx", {})
run, semaine = ctx.get("run"), ctx.get("semaine")

st.title("Tableau de bord")
if run is None:
    st.info("Aucun run à afficher. Lancez un scénario depuis la page Scénarios.")
    st.stop()
if semaine is None:
    st.warning("Aucune semaine dans ce run (tournees.csv absent) : indicateurs hebdomadaires indisponibles.")
    st.stop()
st.markdown(f"<p class='chapeau'>{SM.infos(run.name)['titre']}, semaine {semaine}. M1 ne tourne qu'une fois, au départ.</p>", unsafe_allow_html=True)

TITRES = {"M1": ("Où ouvrir les hubs", "M1 choisit une fois pour toutes les sites à ouvrir et leur taille."),
          "M2": ("Qui fournit quelle commande", "M2 répartit chaque semaine les commandes entre les productrices, en restant équitable."),
          "M3": ("Ce qu'on garde en stock", "M3 décide quoi stocker au hub pour les semaines suivantes."),
          "M4": ("Par où passent les produits", "M4 choisit entre les camions, la poste, un transporteur et les navettes entre hubs."),
          "M5": ("Les tournées des camions", "M5 ordonne les arrêts de chaque camion, jour par jour."),
          "M6": ("Les prix de la semaine suivante", "M6 ajuste les frais, commissions et remises.")}

blocs = I.tableau_de_bord(run, semaine)
for i in range(0, 6, 2):
    paire = st.columns(2, gap="medium")
    for col, mod in zip(paire, list(TITRES)[i:i + 2]):
        with col.container(border=True, key=f"mod_{mod}", height="stretch"):
            titre, role = TITRES[mod]
            st.markdown(f"**{titre}** :gray[{mod}]", help=f"{role} Source : {F.kpi(mod)}.")
            if not F.existe(run, F.kpi(mod)):
                st.warning(f"{F.kpi(mod)} absent du run : indicateurs indisponibles.")
                continue
            items = blocs[mod]
            for k in range(0, len(items), 2):
                for c, (lab, val) in zip(st.columns(2), items[k:k + 2]):
                    c.metric(lab, val)

kg = I.kg_par_mode(run, semaine)
if not kg.empty:
    st.markdown("## Comment les produits voyagent cette semaine")
    d = kg.reset_index()
    d["mode"] = d["element_id"].map(lambda m: G.MODES.get(m, m))
    G.montrer(G.barres(d[d["kg"] > 0], "mode", "kg", "kg"), 220)

st.markdown("## Évolution par semaine")
s = I.series_hebdo(run)


def courbe(titre: str, df, unite: str, pct: bool = False, couleurs=None) -> None:
    st.markdown(f"**{titre}**")
    if len(df):
        G.montrer(G.courbes({c: df[c] for c in df.columns}, unite, pct, couleurs), 240)
    else:
        st.caption(I.INDISPONIBLE)


c1, c2 = st.columns(2)
with c1:
    courbe("Coût du transport, estimé (M4) et des tournées (M5)", s["couts"], "DT")
    courbe("Kg bloqués au transport", s["non_servis"], "kg")
with c2:
    courbe("Commandes acceptées par M2", s["service"], "", True)
    courbe("Part de la flotte utilisée, par hub", s["flotte"].rename(columns=I.noms_points(run)), "", True,
           [carte.couleurs_sites(run).get(h, G.GRIS) for h in s["flotte"].columns])

st.markdown(f"## Ce qui bloque en semaine {semaine}")
st.caption("Prix d'ombre : ce que rapporterait un kilo de capacité en plus là où tout est plein (M4).")
if not F.existe(run, F.PRIX_OMBRE):
    st.warning("prix_ombre.csv absent du run.")
else:
    po = I.prix_ombre_non_nuls(run, semaine)
    if po.empty:
        st.success("Rien n'est saturé cette semaine.")
    else:
        st.dataframe(po, hide_index=True, width="stretch",
                     column_config={"valeur_dt_kg": st.column_config.NumberColumn("DT/kg", format="%.3f")})
