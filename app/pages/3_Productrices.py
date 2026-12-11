"""Page Productrices : offre, ventes, dépôts et revenu d'affichage sur toutes les semaines du run."""
import streamlit as st

import fichiers as F
import indicateurs as I

ctx = st.session_state.get("ctx", {})
run = ctx.get("run")

st.title("Productrices")
if run is None:
    st.info("Aucun run à afficher. Lancez un scénario depuis la page Scénarios.")
    st.stop()

sem = I.semaines(run)
st.caption(f"Run **{run.name}** · semaines {', '.join(map(str, sem)) if sem else I.INDISPONIBLE}")
manquants = [n for n in (F.OFFRES, F.AFFECTATIONS_M2, F.TRANSFERTS_M3, F.PRODUITS, F.PRIX_SEMAINE) if not F.existe(run, n)]
if manquants:
    st.warning("Fichiers absents (colonnes correspondantes indisponibles) : " + ", ".join(manquants))

t = I.table_productrices(run)
if t.empty:
    st.error("points.csv absent ou sans productrice.")
    st.stop()

aff = t.copy()
for c in ("kg déclarés", "kg vendus", "kg déposés"):
    aff[c] = aff[c].map(lambda v: I.fmt(v, "kg"))
aff["part vendue"] = aff["part vendue"].map(lambda v: I.fmt(v, pct=True))
aff["revenu d'affichage (DT)"] = aff["revenu d'affichage (DT)"].map(lambda v: I.fmt(v, "DT", dec=0))
aff["hub"] = aff["hub"].fillna(I.INDISPONIBLE)
st.dataframe(aff, hide_index=True, width="stretch")
st.caption("Revenu d'affichage = prix catalogue (produits.csv) × (1 − commission du produit la semaine de vente, "
           "prix_semaine.csv) × kg vendus (affectations_M2.csv). **Calcul d'affichage**, pas une sortie de module.")

st.markdown("### Revenu d'affichage par productrice")
rev = t.set_index("productrice_id")["revenu d'affichage (DT)"].dropna()
if rev.empty:
    st.caption(I.INDISPONIBLE)
else:
    st.bar_chart(rev, height=300, color=I.EMERAUDE)

st.markdown("### Équité : α par produit (M2)")
st.caption("Indicateur `alpha` de kpi_M2.csv, par semaine.")
al = I.alpha_par_produit(run)
if al.empty:
    st.caption(I.INDISPONIBLE)
else:
    st.dataframe(al, width="stretch")
