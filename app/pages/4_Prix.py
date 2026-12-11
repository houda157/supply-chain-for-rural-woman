"""Page Prix : prix_semaine.csv en tableaux croisés (élément × semaine)."""
import streamlit as st

import fichiers as F
import indicateurs as I

ctx = st.session_state.get("ctx", {})
run = ctx.get("run")

st.title("Prix")
if run is None:
    st.info("Aucun run à afficher. Lancez un scénario depuis la page Scénarios.")
    st.stop()
if not F.existe(run, F.PRIX_SEMAINE):
    st.warning("prix_semaine.csv absent du run : prix indisponibles.")
    st.stop()
st.caption(f"Run **{run.name}** · prix de la semaine t + 1 choisis par M6 (semaine 1 : niveaux de référence de R2)")

for titre, df in I.prix_croises(run).items():
    st.markdown(f"### {titre}")
    if df.empty:
        st.caption(I.INDISPONIBLE)
        continue
    taux = not titre.startswith("Frais")
    if taux:
        aff = df.map(lambda v: I.INDISPONIBLE if I._num(v) is None else f"{v:.1%}")
    else:
        aff = df.map(lambda v: I.fmt(v, "DT", dec=2))
    aff.columns = [f"sem. {c}" for c in aff.columns]
    st.dataframe(aff, width="stretch")
st.caption("Source : M6 · prix_semaine.csv")
