"""Page Prix : prix_semaine.csv en tableaux croisés (élément × semaine)."""
import streamlit as st

import scenarios_meta as SM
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
st.markdown(f"<p class='chapeau'>{SM.infos(run.name)['titre']}. Chaque semaine, M6 fixe les prix de la suivante ; la semaine 1 part des "
            "niveaux de référence.</p>", unsafe_allow_html=True)

pr, noms = F.lire(run, F.PRODUITS), {}
if "nom" in pr:
    noms = dict(zip(pr["produit_id"], pr["nom"]))
AIDE = {"Frais": "Ce que paie le client pour chaque commande, selon sa zone.",
        "Commission": "Part du prix gardée par la plateforme.", "Remise": "Réduction offerte au client."}
for titre, df in I.prix_croises(run).items():
    st.markdown(f"## {titre}")
    st.caption(AIDE[titre.split()[0]])
    if df.empty:
        st.caption(I.INDISPONIBLE)
        continue
    taux = not titre.startswith("Frais")
    v = (df * 100 if taux else df).rename(index=noms)
    sem = [f"Semaine {c}" for c in v.columns]
    v.columns = sem
    v.index.name = "Produit" if taux else "Zone"
    v["Évolution"] = v[sem].apply(lambda r: [None if x != x else float(x) for x in r], axis=1)
    conf = {c: st.column_config.NumberColumn(format="%.1f %%" if taux else "%.2f DT") for c in sem}
    conf["Évolution"] = st.column_config.LineChartColumn("Évolution", y_min=0)
    st.dataframe(v, width="stretch", column_config=conf)
st.caption("Source : M6, prix_semaine.csv")
