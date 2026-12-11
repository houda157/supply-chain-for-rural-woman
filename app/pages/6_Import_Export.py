"""Page Import / Export : remplacer un fichier de données fixes du run, exporter le run (Excel, zip)."""
import io

import pandas as pd
import streamlit as st

import fichiers as F
import runs as R

ctx = st.session_state.get("ctx", {})
run = ctx.get("run")

st.title("Import / Export")
if run is None:
    st.info("Aucun run sélectionné. Lancez un scénario depuis la page Scénarios.")
    st.stop()
st.caption(f"Run **{run.name}**")

st.markdown("### Importer des données fixes")
st.caption("Le fichier remplace celui du run seulement si ses colonnes sont exactement celles du catalogue "
           "(mêmes noms, même ordre). Les modules ne sont pas relancés : relancez le scénario pour recalculer.")
envoi = st.file_uploader("Fichier CSV", type=["csv"])
if envoi is not None:
    cible = st.selectbox("Fichier du run à remplacer", F.FIXES,
                         index=F.FIXES.index(envoi.name) if envoi.name in F.FIXES else 0)
    try:
        df = pd.read_csv(io.BytesIO(envoi.getvalue()), dtype=str, keep_default_na=False)
    except Exception as e:  # noqa: BLE001 - fichier illisible : message, pas de plantage
        st.error(f"Lecture impossible : {e}")
        df = None
    if df is not None:
        erreur = R.verifier_import(cible, df)
        if erreur:
            st.error(erreur)
        else:
            st.success(f"Colonnes conformes au catalogue ({len(df)} lignes).")
            if st.button(f"Remplacer {cible} dans {run.name}", type="primary"):
                df.to_csv(run / cible, index=False)
                st.success(f"{cible} remplacé dans {run.name}.")

st.markdown("### Exporter le run")


@st.cache_data(show_spinner="Préparation de l'export…", max_entries=8)
def _exports(chemin: str, signature: tuple):
    return R.export_excel(chemin), R.export_zip(chemin)


xlsx, zp = _exports(str(run), F.signature(run))
c1, c2 = st.columns(2)
c1.download_button("Excel (une feuille par fichier)", xlsx, file_name=f"{run.name}.xlsx",
                   mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
c2.download_button("Zip des CSV", zp, file_name=f"{run.name}.zip", mime="application/zip")
st.caption(f"{len(F.fichiers_csv(run))} fichiers CSV dans le run.")
