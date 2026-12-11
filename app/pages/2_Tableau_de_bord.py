"""Page Tableau de bord : KPI de chaque module pour la semaine choisie, courbes, prix d'ombre."""
import streamlit as st

import fichiers as F
import indicateurs as I

ctx = st.session_state.get("ctx", {})
run, semaine = ctx.get("run"), ctx.get("semaine")

st.title("Tableau de bord")
if run is None:
    st.info("Aucun run à afficher. Lancez un scénario depuis la page Scénarios.")
    st.stop()
if semaine is None:
    st.warning("Aucune semaine dans ce run (tournees.csv absent) : indicateurs hebdomadaires indisponibles.")
    st.stop()
st.caption(f"Run **{run.name}** · semaine **{semaine}** (M1 : une fois pour tout l'horizon)")

TITRES = {"M1": "M1 · Localisation des hubs", "M2": "M2 · Affectation des commandes", "M3": "M3 · Stock tampon",
          "M4": "M4 · Flux et canaux", "M5": "M5 · Tournées", "M6": "M6 · Tarification"}

blocs = I.tableau_de_bord(run, semaine)
for i in range(0, 6, 2):
    paire = st.columns(2, gap="large")
    for col, mod in zip(paire, list(TITRES)[i:i + 2]):
        with col.container(border=True):
            st.markdown(f"**{TITRES[mod]}**")
            if not F.existe(run, F.kpi(mod)):
                st.warning(f"{F.kpi(mod)} absent du run : indicateurs indisponibles.")
                continue
            items = blocs[mod]
            cols = st.columns(len(items))
            for c, (lab, val) in zip(cols, items):
                c.metric(lab, val)
            if mod == "M4":
                kg = I.kg_par_mode(run, semaine)
                if kg.empty:
                    st.caption(f"kg par mode : {I.INDISPONIBLE}")
                else:
                    st.caption("kg transportés par mode")
                    st.bar_chart(kg, height=160, color=I.ACCENT)
            st.caption(f"Source : {F.kpi(mod)}")

st.markdown("### Évolution par semaine")
s = I.series_hebdo(run)


def courbe(titre: str, df) -> None:
    # Instructions explicites : une expression « a if c else b » seule sur sa ligne serait
    # affichée telle quelle par la « magie » de Streamlit.
    st.markdown(f"**{titre}**")
    if len(df):
        st.line_chart(df, height=240)
    else:
        st.caption(I.INDISPONIBLE)


c1, c2 = st.columns(2)
with c1:
    courbe("Coût M4 (estimé) et M5 (réel)", s["couts"])
    courbe("kg non servis (M4 + M5)", s["non_servis"])
with c2:
    courbe("Taux de service M2", s["service"])
    courbe("Utilisation de la flotte par hub (M4)", s["flotte"])

st.markdown(f"### Prix d'ombre non nuls · semaine {semaine}")
st.caption("Gain (DT) d'un kg de capacité en plus sur une contrainte saturée de M4 (prix_ombre.csv).")
if not F.existe(run, F.PRIX_OMBRE):
    st.warning("prix_ombre.csv absent du run.")
else:
    po = I.prix_ombre_non_nuls(run, semaine)
    if po.empty:
        st.success("Aucune capacité saturée cette semaine : tous les prix d'ombre sont nuls.")
    else:
        st.dataframe(po, hide_index=True, width="stretch",
                     column_config={"valeur_dt_kg": st.column_config.NumberColumn("DT/kg", format="%.3f")})
